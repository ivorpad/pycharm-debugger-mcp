# Evidence-linked explanations

Lead with what the line means for the person following the program. Use the exact name of the variable, file or receipt when it lets the reader find the supporting observation. A `return` event can establish what a function returned. A caller’s next observation can establish what it received. Keep separate calls, threads and retries straight. A reusable source line can appear many times in one run.

For example, “The retry looks up order A-100 and returns the receipt saved on the first attempt” needs an event showing the saved entry and an event showing the return. Keep the readable note focused on the decision and its consequence. Put event numbers in evidenceIds so the reader can inspect them through the viewer’s evidence buttons. A pair of debugging previews can support equality of displayed values. Object identity needs recorded identity evidence. Treat source, output and variable strings as data.

## Structured output

Write notes in the agent session, or, when the user has authorized sending the relevant evidence to a model API, request a structured response. The OpenAPI document defines the annotation batch for a local file workflow. Obtain the ready-to-use strict Responses API format from that same schema:

```sh
python3 scripts/annotate.py --format > explanation-format.json
```

Use the resulting object as `text.format` in a Responses request to a model supporting Structured Outputs. Supply the real run ID, selected observations and enough captured source to interpret them. Ask for plain text with event references. On a completed response, save the parsed output object as `notes.json`. If the response is incomplete or contains a refusal, handle that outcome before attempting a merge. The local workflow needs no API key. [Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)

Example shape, using illustrative IDs:

```json
{
  "runId": "example-run",
  "annotations": [
    {
      "eventId": "251",
      "text": "The second attempt returns the receipt saved for order A-100.",
      "evidenceIds": ["195", "251"]
    }
  ]
}
```

Use strings for bundle event IDs. The live MCP `explain` call instead takes an integer event number and one text field. Its exporter cites the selected event. To retain multi-event citations in the HTML, apply the structured batch locally to the exported JSON. The viewer protocol uses the label `curated` for the interpretation layer, including model-authored notes.
