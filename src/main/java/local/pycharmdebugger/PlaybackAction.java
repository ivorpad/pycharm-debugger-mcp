package local.pycharmdebugger;

import com.intellij.execution.RunManager;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.project.DumbAwareAction;
import com.intellij.openapi.ui.Messages;
import com.intellij.openapi.application.ApplicationManager;
import kotlinx.serialization.json.JsonObject;

import java.util.concurrent.CompletableFuture;

public final class PlaybackAction extends DumbAwareAction {
    @Override public void actionPerformed(AnActionEvent event) {
        var project = event.getProject();
        if (project == null) return;
        var settings = RunManager.getInstance(project).getSelectedConfiguration();
        var result = new CompletableFuture<JsonObject>();
        result.whenComplete((data, error) -> {
            String message = error != null ? error.getMessage() : DebuggerToolsProvider.optionalString(data, "error");
            if (message != null) ApplicationManager.getApplication().invokeLater(() -> {
                if (!project.isDisposed()) Messages.showErrorDialog(project, message, "Execution Playback");
            });
        });
        try {
            PlaybackTool.record(project, settings, result);
        } catch (RuntimeException error) {
            result.completeExceptionally(error);
        }
    }
}
