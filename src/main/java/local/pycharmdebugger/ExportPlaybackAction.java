package local.pycharmdebugger;

import com.intellij.openapi.actionSystem.ActionUpdateThread;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.fileEditor.FileEditorManager;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.fileEditor.impl.HTMLEditorProvider;
import com.intellij.openapi.project.DumbAwareAction;
import com.intellij.openapi.ui.Messages;
import kotlinx.serialization.json.Json;
import kotlinx.serialization.json.JsonObject;
import java.nio.file.Files;
import java.nio.file.Path;

public final class ExportPlaybackAction extends DumbAwareAction {
    @Override public ActionUpdateThread getActionUpdateThread() { return ActionUpdateThread.EDT; }

    private static Path recording(AnActionEvent event) {
        var project = event.getProject();
        if (project == null) return null;
        var editor = FileEditorManager.getInstance(project).getSelectedEditor();
        return editor == null || editor.getFile() == null ? null : editor.getFile().getUserData(PlaybackTool.PLAYBACK_RUN);
    }

    @Override public void update(AnActionEvent event) {
        event.getPresentation().setEnabled(event.getProject() != null && recording(event) != null);
    }

    @Override public void actionPerformed(AnActionEvent event) {
        var project = event.getProject();
        Path run = recording(event);
        if (project == null || run == null) return;
        var app = ApplicationManager.getApplication();
        app.executeOnPooledThread(() -> {
            try {
                var meta = (JsonObject) Json.Default.parseToJsonElement(Files.readString(run.resolve("recording.json")));
                var result = PlaybackTool.export(run, meta);
                Path html = Path.of(DebuggerToolsProvider.string(result, "htmlPath"));
                app.invokeLater(() -> {
                    if (!project.isDisposed()) HTMLEditorProvider.openEditor(project, "Execution Lab · " + run.getFileName().toString().substring(0, 8),
                            HTMLEditorProvider.Request.url(html.toUri().toString()));
                });
            } catch (Exception e) {
                app.invokeLater(() -> {
                    if (!project.isDisposed()) Messages.showErrorDialog(project, e.getMessage(), "Execution Lab Export");
                });
            }
        });
    }
}
