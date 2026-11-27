package local.pycharmdebugger;

import kotlinx.serialization.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;

import static local.pycharmdebugger.DebuggerToolsProvider.object;
import static local.pycharmdebugger.DebuggerToolsProvider.string;

/** Convert the saved run once. Both exports share the exact serialized evidence prefix. */
final class ExecutionLabExport {
    private final Map<String, String> names = new HashMap<>();
    private final Map<String, String> previous = new HashMap<>();
    private final Map<String, Integer> lineCounts = new HashMap<>();

    static JsonObject write(Path run, JsonObject metadata, JsonObject notes) throws IOException {
        var export = new ExecutionLabExport();
        Path dir = Files.createTempDirectory(run, ".export-");
        Path annotated = dir.resolve("bundle.json"), ablated = dir.resolve("evidence-only.json");
        Path viewer = dir.resolve("execution_lab.html");
        try {
            export.writeEvidence(run, annotated, metadata, notes);
            Files.copy(annotated, ablated);
            appendPresentation(annotated, notes);
            appendPresentation(ablated, object());
            try (var input = ExecutionLabExport.class.getResourceAsStream("/playback/execution_lab_template.html");
                 var out = Files.newBufferedWriter(viewer); var json = Files.newBufferedReader(annotated)) {
                String template = new String(Objects.requireNonNull(input).readAllBytes(), StandardCharsets.UTF_8);
                String marker = "__PLAYBACK_CATALOG__";
                int i = template.indexOf(marker);
                if (i < 0) throw new IOException("Execution Lab template is missing its recording slot.");
                out.write(template.substring(0, i));
                out.write("[{\"id\":\"playback\",\"title\":" + safe(metadata.get("entry")) + ",\"bundle\":");
                json.transferTo(out);
                out.write("}]");
                out.write(template.substring(i + marker.length()));
            }
            Path dest = run.resolve("execution-lab-" + UUID.randomUUID());
            Files.move(dir, dest, StandardCopyOption.ATOMIC_MOVE);
            return object("outcome", "exported", "total", metadata.get("count"), "annotations", notes.size(),
                    "bundlePath", dest.resolve(annotated.getFileName()).toString(),
                    "evidenceOnlyPath", dest.resolve(ablated.getFileName()).toString(),
                    "htmlPath", dest.resolve(viewer.getFileName()).toString());
        } finally {
            Files.deleteIfExists(viewer);
            Files.deleteIfExists(ablated);
            Files.deleteIfExists(annotated);
            Files.deleteIfExists(dir);
        }
    }

    private void writeEvidence(Path dir, Path file, JsonObject meta, JsonObject notes) throws IOException {
        var sources = new ArrayList<JsonObject>();
        var text = (JsonObject) meta.get("sourceText");
        var limitations = new ArrayList<>(List.of(
                "Python monitoring callbacks cover project frames in one process. Stack entries omit external frames.",
                "Values are saved display previews. Their original types, heap identities and task IDs are unavailable.",
                "Source hashes cover the exported UTF-8 text. New recordings normalize line endings to LF. Exit codes and output were not recorded."));
        if (text == null) limitations.add("This older recording stored source lines. Line endings were reconstructed with LF.");
        for (var entry : ((JsonObject) meta.get("sources")).entrySet()) {
            String path = entry.getKey();
            var lines = (JsonArray) entry.getValue();
            if ((text == null && lines.isEmpty()) || (text != null && !text.containsKey(path))) continue;
            String code = text == null ? String.join("\n", lines.stream().map(v -> ((JsonPrimitive)v).getContent()).toList())
                    : ((JsonPrimitive)text.get(path)).getContent();
            sources.add(object("id", path, "path", path, "code", code, "sha256", sha256(code)));
            lineCounts.put(path, lines.size());
        }
        var run = object("id", dir.getFileName().toString(), "title", meta.get("entry"), "description", meta.get("outcome"),
                "backend", "pycharm-pydevd", "captureKind", "debugger", "pythonVersion", meta.getOrDefault("pythonVersion",
                        JsonElementKt.JsonPrimitive("unknown")), "limitations", limitations);
        int count = 0;
        try (var out = Files.newBufferedWriter(file); var in = Files.newBufferedReader(dir.resolve("steps.jsonl"))) {
            out.write("{\"schemaVersion\":\"1.0\",\"run\":" + safe(run) + ",\"sources\":" + safe(new JsonArray(sources)) + ",\"events\":[");
            String line;
            while ((line = in.readLine()) != null) {
                var row = (JsonObject) Json.Default.parseToJsonElement(line);
                int id = ++count;
                if (!Integer.toString(id).equals(row.get("id").toString())) throw new IOException("Unexpected step ID at " + id);
                if (id > 1) out.write(',');
                out.write(safe(event(row, id)));
                out.newLine();
            }
            out.write("],");
        }
        if (count != Integer.parseInt(meta.get("count").toString())) throw new IOException("Step count differs from the recording.");
        for (var key : notes.keySet()) {
            int id = Integer.parseInt(key);
            if (id < 1 || id > count || !key.equals(Integer.toString(id))) throw new IOException("Unknown explanation event " + key);
        }
    }

    private JsonObject event(JsonObject row, int id) {
        String call = row.get("call").toString(), kind = string(row, "kind"), path = string(row, "file");
        int line = Integer.parseInt(row.get("line").toString());
        boolean hasLine = line > 0 && line <= lineCounts.getOrDefault(path, 0);
        String snapshot = "s" + id;
        var pos = hasLine ? object("sourceId", path, "line", line, "phase", kind.equals("line") ? "before" : "unknown") : null;
        names.put(call, string(row, "function"));
        var frames = new ArrayList<JsonObject>();
        frames.add(frame(call, hasLine ? path : null, hasLine ? line : null));
        for (var caller : (JsonArray)row.get("stack")) frames.add(frame(caller.toString(), null, null));
        var values = new ArrayList<JsonObject>();
        for (var local : ((JsonObject)row.get("locals")).entrySet())
            values.add(object("name", local.getKey(), "scope", "local", "value", preview((JsonPrimitive)local.getValue())));
        var data = new LinkedHashMap<>(object("id", snapshot, "previousSnapshotId", previous.put(call, snapshot),
                "pauseId", null, "coherence", "verified", "position", pos, "reason", kind,
                "context", object("threadId", row.get("thread").toString(), "taskId", null, "frameId", call),
                "frames", frames, "values", values, "heap", List.of(), "stackComplete", false,
                "coverage", "instrumented-observation", "originReportRefs", List.of(), "rawRefs", List.of()));
        if (row.containsKey("value")) data.put("result", preview((JsonPrimitive)row.get("value")));
        if (row.containsKey("exception")) data.put("exception", object("type", row.get("exception"), "message", "",
                "phase", kind.equals("exception") ? "raised" : kind.equals("unwind") ? "propagating" : "unknown"));
        if (kind.equals("return") || kind.equals("unwind")) {
            names.remove(call);
            previous.remove(call);
        }
        return object("id", Integer.toString(id), "seq", id, "kind", "snapshot", "snapshot", new JsonObject(data));
    }

    private JsonObject frame(String call, String path, Integer line) {
        return object("id", call, "invocationId", call, "name", names.get(call), "sourceId", path, "line", line);
    }

    private static JsonObject preview(JsonPrimitive value) {
        String text = value.getContent();
        if (text.equals("<redacted>") || text.equals("<opaque>"))
            return object("kind", "unavailable", "reason", text.substring(1, text.length() - 1), "message", text);
        return object("kind", "preview", "type", "unknown", "text", value, "representation", "bounded recorder display",
                "truncated", containsOmission(text), "hasChildren", false);
    }

    // Only markers outside quoted Python strings indicate omissions.
    private static boolean containsOmission(String text) {
        char quote = 0;
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (quote != 0) {
                if (c == '\\') i++;
                else if (c == quote) quote = 0;
            } else if (c == '\'' || c == '"') {
                quote = c;
            } else if (c == '…' || text.startsWith("<opaque>", i) || text.startsWith("<large integer>", i)) {
                return true;
            }
        }
        return false;
    }

    private static void appendPresentation(Path file, JsonObject notes) throws IOException {
        var annotations = notes.entrySet().stream().map(e -> object("eventId", e.getKey(), "text", e.getValue(),
                "evidenceIds", List.of(e.getKey()), "basis", "curated")).toList();
        Files.writeString(file, "\"presentation\":" + safe(object("annotations", annotations, "chapters", List.of())) + "}",
                StandardOpenOption.APPEND);
    }

    private static String safe(JsonElement value) { return value.toString().replace("<", "\\u003c"); }

    private static String sha256(String code) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(code.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) { throw new AssertionError(e); }
    }
}
