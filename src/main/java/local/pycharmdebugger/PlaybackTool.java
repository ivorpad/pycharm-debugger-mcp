package local.pycharmdebugger;

import com.intellij.execution.RunnerAndConfigurationSettings;
import com.intellij.execution.RunManager;
import com.intellij.openapi.roots.ProjectFileIndex;
import com.jetbrains.python.run.PythonConfigurationType;
import com.intellij.execution.impl.RunnerAndConfigurationSettingsImpl;
import com.intellij.execution.process.ProcessAdapter;
import com.intellij.execution.process.ProcessEvent;
import com.intellij.execution.process.ProcessHandler;
import com.intellij.mcpserver.McpTool;
import com.intellij.mcpserver.McpToolsProvider;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.application.PathManager;
import com.intellij.openapi.fileEditor.FileDocumentManager;
import com.intellij.openapi.fileEditor.FileEditorManager;
import com.intellij.openapi.util.Key;
import com.intellij.openapi.fileEditor.impl.HTMLEditorProvider;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import com.intellij.util.execution.ParametersListUtil;
import com.jetbrains.python.debugger.PyDebugRunner;
import com.jetbrains.python.run.PythonRunConfiguration;
import com.jetbrains.python.sdk.PythonSdkUtil;
import kotlinx.serialization.json.Json;
import kotlinx.serialization.json.JsonElement;
import kotlinx.serialization.json.JsonObject;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicBoolean;

import static local.pycharmdebugger.DebuggerToolsProvider.*;

public final class PlaybackTool implements McpToolsProvider {
    private static final String ORIGINAL = "execution_playback.html", EXPLAINED = "explained.html";
    private static final String NOTES = "<script type=\"application/json\" id=\"notes\">";

    static final Key<Path> PLAYBACK_RUN = Key.create("debugger.playback.run");

    @Override public List<McpTool> getTools() {
        return List.of(tool("debugger_playback",
                "Record a local Python script once using pydevd, then read its steps or open playback in PyCharm. "
                + "Use read to get observed events and source before supplying a plain-English explanation for a specific event. "
                + "Use export to save Execution Lab JSON with and without explanations, plus an offline viewer.",
                """
                "action":{"type":"string","enum":["record","read","explain","open","export"]},
                "filePath":{"type":"string"},"configurationName":{"type":"string"},"runId":{"type":"string"},
                "offset":{"type":"integer","minimum":0},"limit":{"type":"integer","minimum":1,"maximum":50},
                "eventId":{"type":"integer","minimum":1},"text":{"type":"string","maxLength":4000}
                """, Set.of("action"), false, PlaybackTool::handle));
    }

    private static void handle(Context c, CompletableFuture<JsonObject> out) {
        var args = c.args();
        var project = c.project();
        var action = string(args, "action");
        if (action.equals("record")) {
            if (args.containsKey("filePath") == args.containsKey("configurationName"))
                throw new IllegalArgumentException("Choose one filePath or configurationName.");
            var settings = args.containsKey("filePath") ? scriptForFile(project, args)
                    : LaunchTools.named(project, string(args, "configurationName"));
            record(project, settings, out);
            return;
        }
        Path dir = base(project).resolve(UUID.fromString(string(args, "runId")).toString());
        ApplicationManager.getApplication().executeOnPooledThread(() -> {
            try {
                if (!Files.isDirectory(dir)) throw new IllegalArgumentException("Unknown playback run for this project.");
                Path original = dir.resolve(ORIGINAL);
                if (!Files.isRegularFile(original)) {
                    var ended = dir.resolve("ended.txt");
                    out.complete(Files.exists(ended) ? object("outcome", "incomplete", "message", Files.readString(ended))
                            : object("outcome", "pending", "message", "A finished recording is unavailable. Check the Debug session and console."));
                    return;
                }
                var meta = parse(Files.readString(dir.resolve("recording.json")));
                int count = Integer.parseInt(meta.get("count").toString());
                Path html = Files.exists(dir.resolve(EXPLAINED)) ? dir.resolve(EXPLAINED) : original;
                switch (action) {
                    case "read" -> {
                        int offset = integer(args, "offset", 0, 0, Integer.MAX_VALUE);
                        int limit = integer(args, "limit", 20, 1, 50);
                        var rows = new ArrayList<JsonObject>();
                        var sources = (JsonObject) meta.get("sources");
                        try (var lines = Files.lines(dir.resolve("steps.jsonl"))) {
                            lines.skip(offset).limit(limit).map(PlaybackTool::parse).forEach(row -> {
                                var source = (kotlinx.serialization.json.JsonArray) sources.get(string(row, "file"));
                                int line = Integer.parseInt(row.get("line").toString());
                                rows.add(SetupTool.with(row, object("code", line > 0 && line <= source.size() ? source.get(line - 1) : null)));
                            });
                        }
                        long next = (long) offset + rows.size();
                        out.complete(object("outcome", meta.get("outcome"), "total", count, "events", rows,
                                "nextOffset", next < count ? next : null, "htmlPath", html.toString()));
                    }
                    case "explain" -> {
                        int event = integer(args, "eventId", 0, 1, count);
                        if (event < 1 || event > count) throw new IllegalArgumentException("Select a recorded eventId.");
                        String prose = string(args, "text");
                        if (prose.length() > 4000) throw new IllegalArgumentException("Use at most 4000 characters.");
                        annotate(dir, event, prose);
                        out.complete(object("eventId", event, "htmlPath", dir.resolve(EXPLAINED).toString()));
                    }
                    case "open" -> open(project, dir, out);
                    case "export" -> out.complete(export(dir, meta));
                    default -> throw new IllegalArgumentException("Unknown playback action.");
                }
            } catch (Exception e) { out.completeExceptionally(e); }
        });
    }

    static JsonObject export(Path dir, JsonObject meta) throws IOException {
        Path explained = dir.resolve(EXPLAINED);
        JsonObject notes = object();
        if (Files.exists(explained)) {
            try (var input = Files.newBufferedReader(explained)) {
                String line;
                while ((line = input.readLine()) != null && !line.startsWith(NOTES)) { }
                if (line == null) throw new IOException("Missing explanation block in playback.");
                notes = parse(line.substring(NOTES.length(), line.lastIndexOf("</script>")));
            }
        }
        return ExecutionLabExport.write(dir, meta, notes);
    }

    private static RunnerAndConfigurationSettings scriptForFile(Project project, JsonObject args) {
        var file = LaunchTools.projectFile(project, args);
        if (!Set.of("py", "pyw").contains(Objects.toString(file.getExtension(), "")))
            throw new IllegalArgumentException("Choose a Python script file for playback.");
        var factory = PythonConfigurationType.getInstance().getConfigurationFactories()[0];
        var settings = RunManager.getInstance(project).createConfiguration(file.getName(), factory);
        var config = (PythonRunConfiguration) settings.getConfiguration();
        config.setModule(ProjectFileIndex.getInstance(project).getModuleForFile(file));
        config.setModuleMode(false);
        config.setScriptName(file.getPath());
        config.setWorkingDirectory(file.getParent().getPath());
        return settings;
    }

    private static JsonObject parse(String json) { return (JsonObject) Json.Default.parseToJsonElement(json); }

    private static Path base(Project p) {
        return PathManager.getSystemDir().resolve("debugger-playback").resolve(p.getLocationHash());
    }

    static void record(Project p, RunnerAndConfigurationSettings settings, CompletableFuture<JsonObject> out) {
        if (!(settings instanceof RunnerAndConfigurationSettingsImpl original)
                || !(original.getConfiguration() instanceof PythonRunConfiguration script)
                || script.isModuleMode() || script.getScriptName() == null || script.getScriptName().isBlank())
            throw new IllegalArgumentException("Select a Python script run configuration for playback.");
        if (script.getSdk() == null || PythonSdkUtil.isRemote(script.getSdk()))
            throw new IllegalArgumentException("Select a local GIL-enabled CPython 3.12–3.15 interpreter for this configuration.");
        Path root = Path.of(Objects.requireNonNull(p.getBasePath(), "Open a local project."));
        String entry = script.getScriptName();
        Path working = Path.of(Objects.requireNonNullElse(script.getWorkingDirectory(), ""));
        Path target = root.resolve(working).resolve(entry).normalize();
        if (!target.startsWith(root) || !Files.isRegularFile(target))
            throw new IllegalArgumentException("Select a script inside the open project.");
        String id = UUID.randomUUID().toString();
        Path dir = base(p).resolve(id);
        var copy = original.clone();
        copy.setName("Playback " + settings.getName() + " (" + id.substring(0, 8) + ")");
        var config = (PythonRunConfiguration) copy.getConfiguration();
        try {
            Files.createDirectories(dir);
            for (String file : List.of("capture.py", "viewer_template.html")) {
                try (var resource = PlaybackTool.class.getResourceAsStream("/playback/" + file)) {
                    Files.copy(Objects.requireNonNull(resource, file), dir.resolve(file));
                }
            }
        } catch (IOException e) { throw new UncheckedIOException(e); }
        String prefix = ParametersListUtil.join(root.toString(), dir.toString(), target.toString());
        config.setScriptName(dir.resolve("capture.py").toString());
        config.setScriptParameters(prefix + " " + Objects.toString(script.getScriptParameters(), ""));
        FileDocumentManager.getInstance().saveAllDocuments();
        var launched = new CompletableFuture<JsonObject>();
        launched.whenComplete((result, error) -> {
            if (error != null) out.completeExceptionally(error);
            else out.complete(SetupTool.with(result, object("runId", id, "htmlPath", dir.resolve(ORIGINAL).toString(),
                    "next", SetupTool.call(p, "debugger_playback", object("action", "read", "runId", id)))));
        });
        LaunchTools.start(p, copy, launched, new PyDebugRunner(), handler -> watch(p, dir, handler));
    }

    private static void watch(Project p, Path dir, ProcessHandler handler) {
        if (handler == null) {
            try { Files.writeString(dir.resolve("ended.txt"), "PyCharm could not start the Debug process."); }
            catch (IOException e) { com.intellij.openapi.diagnostic.Logger.getInstance(PlaybackTool.class).warn(e); }
            return;
        }
        var notified = new AtomicBoolean();
        Runnable finished = () -> {
            if (!notified.compareAndSet(false, true)) return;
            if (Files.isRegularFile(dir.resolve(ORIGINAL))) open(p, dir, null);
            else {
                String message = "The process exited before playback was saved. Check the Debug console for the interpreter or script error.";
                try { Files.writeString(dir.resolve("ended.txt"), message); }
                catch (IOException e) { com.intellij.openapi.diagnostic.Logger.getInstance(PlaybackTool.class).warn(e); }
                ApplicationManager.getApplication().invokeLater(() -> {
                    if (!p.isDisposed()) Messages.showWarningDialog(p, message, "Execution Playback");
                });
            }
        };
        handler.addProcessListener(new ProcessAdapter() {
            @Override public void processTerminated(ProcessEvent event) { finished.run(); }
        });
        if (handler.isProcessTerminated()) finished.run();
    }

    private static void open(Project project, Path dir, CompletableFuture<JsonObject> result) {
        ApplicationManager.getApplication().invokeLater(() -> {
            try {
                if (project.isDisposed()) throw new IllegalStateException("The project was closed.");
                var manager = FileEditorManager.getInstance(project);
                for (var tab : manager.getOpenFiles()) {
                    if (!dir.equals(tab.getUserData(PLAYBACK_RUN))) continue;
                    if (result == null) return; // An explicit open already displayed this run.
                    manager.closeFile(tab);
                }
                Path html = Files.exists(dir.resolve(EXPLAINED)) ? dir.resolve(EXPLAINED) : dir.resolve(ORIGINAL);
                var editor = HTMLEditorProvider.openEditor(project, "Execution Playback · " + dir.getFileName().toString().substring(0, 8),
                        HTMLEditorProvider.Request.url(html.toUri().toString()));
                if (editor == null || editor.getClass().getSimpleName().contains("Mock"))
                    throw new IllegalStateException("Enable PyCharm’s embedded browser to view playback in the IDE. The saved page is at " + html);
                editor.getFile().putUserData(PLAYBACK_RUN, dir);
                if (result != null) result.complete(object("outcome", "opened", "htmlPath", html.toString()));
            } catch (RuntimeException e) {
                if (result != null) result.completeExceptionally(e);
                else if (!project.isDisposed()) Messages.showWarningDialog(project, e.getMessage(), "Execution Playback");
            }
        });
    }

    // The annotated HTML holds the complete note map. A single rename publishes notes and page together.
    private static synchronized void annotate(Path dir, int id, String prose) throws IOException {
        Path dest = dir.resolve(EXPLAINED);
        Path tmp = Files.createTempFile(dir, "notes-", ".tmp");
        try {
            try (var input = Files.newBufferedReader(Files.exists(dest) ? dest : dir.resolve(ORIGINAL));
                 var output = Files.newBufferedWriter(tmp)) {
                String line;
                while ((line = input.readLine()) != null && !line.startsWith(NOTES)) {
                    output.write(line);
                    output.newLine();
                }
                if (line == null) throw new IOException("Missing explanation block in playback template.");
                var notes = new LinkedHashMap<String, JsonElement>(parse(line.substring(NOTES.length(), line.lastIndexOf("</script>"))));
                notes.put(Integer.toString(id), kotlinx.serialization.json.JsonElementKt.JsonPrimitive(prose));
                output.write(NOTES + new JsonObject(notes).toString().replace("<", "\\u003c") + "</script>");
                output.newLine();
                input.transferTo(output);
            }
            Files.move(tmp, dest, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally { Files.deleteIfExists(tmp); }
    }
}
