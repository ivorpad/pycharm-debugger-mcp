package local.pycharmdebugger;

import com.intellij.execution.RunnerAndConfigurationSettings;
import com.intellij.execution.configurations.RunProfile;
import com.intellij.execution.runners.ProgramRunner;
import com.intellij.ide.plugins.PluginManagerCore;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.application.ModalityState;
import com.intellij.openapi.extensions.PluginId;
import com.intellij.openapi.project.Project;
import kotlinx.serialization.json.JsonObject;

import java.util.concurrent.CompletableFuture;

import static local.pycharmdebugger.DebuggerToolsProvider.object;
import static local.pycharmdebugger.SetupTool.call;

final class RecordingLaunch {
    private static final PluginId PLUGIN = PluginId.getId("local.argument.origin");

    static boolean available() {
        var plugin = PluginManagerCore.getPlugin(PLUGIN);
        return plugin != null && plugin.isEnabled();
    }

    static void start(Project project, RunnerAndConfigurationSettings settings, CompletableFuture<JsonObject> out) {
        var plugin = PluginManagerCore.getPlugin(PLUGIN);
        if (!available()) {
            out.complete(object("outcome", "needs_plugin", "message", "Install or enable Argument Origin 0.4.5 or later in Settings → Plugins."));
            return;
        }
        // Argument Origin is optional. Use its preflight and runner from the installed plugin.
        try {
            var setup = plugin.getPluginClassLoader().loadClass("origin.RecordingSetup");
            var profile = settings.getConfiguration();
            var check = (CompletableFuture<?>) setup.getMethod("check", RunProfile.class).invoke(null, profile);
            var runner = (ProgramRunner<?>) setup.getMethod("runner").invoke(null);
            String adjustments = (String) setup.getMethod("adjustments", RunProfile.class).invoke(null, profile);
            check.whenComplete((problem, error) -> ApplicationManager.getApplication().invokeLater(() -> {
                if (out.isDone()) return;
                try {
                    if (error != null) { out.completeExceptionally(error); return; }
                    if (project.isDisposed()) throw new IllegalStateException("The project was closed.");
                    if (problem != null) {
                        out.complete(object("outcome", "blocked", "configurationName", settings.getName(), "message", problem.toString()));
                        return;
                    }
                    var active = LaunchTools.matching(project, settings);
                    if (!active.isEmpty()) {
                        var stops = active.stream().map(session -> call(project, "debugger_control",
                                object("action", "stop", "sessionId", DebuggerToolsProvider.sessionId(session)))).toList();
                        out.complete(object("outcome", "already_active", "message", "This configuration is already running. For a fresh recording, stop its session and repeat setup.",
                                "stop", stops, "retry", call(project, "debugger_setup", object("mode", "record", "configurationName", settings.getName()))));
                        return;
                    }
                    var started = new CompletableFuture<JsonObject>();
                    started.thenAccept(result -> out.complete(SetupTool.with(result, object("adjustments", adjustments,
                            "next", call(project, "debugger_status", object())))));
                    LaunchTools.start(project, settings, started, runner);
                } catch (RuntimeException e) { out.completeExceptionally(e); }
            }, ModalityState.any()));
        } catch (ClassNotFoundException | NoSuchMethodException e) {
            out.complete(object("outcome", "needs_plugin", "message", "Update Argument Origin to 0.4.5 or later and restart PyCharm."));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("Could not prepare recording: " + e.getCause(), e);
        }
    }
}
