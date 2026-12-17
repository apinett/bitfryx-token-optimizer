# n8n mode: workflows without the weight of the export

An n8n export carries positions, ids, `webhookId`s, `pinData` (pinned data, possibly hundreds
of rows), metadata and the full code of every node. To reason about the flow you only need
names, types, the parameters that matter and the connections. In tests, a workflow with
`pinData` went from ~12,600 to ~400 estimated tokens as an outline.

## Flow

1. **Outline first**: `python n8n_slim.py workflow.json`
   - nodes with type, credential (name only), non-empty parameters and the first lines of every
     code node;
   - connections `A → B`, with `[true]/[false]` on IF nodes and `[0]/[1]…` on Switch nodes.
2. **One node in detail**: `--node "Node name"` prints its clean JSON plus what flows in and out.
   Use it for the node that must change, not for all of them.
3. **Clean JSON**: `--json` when an editable JSON is needed. It is not re-importable as is
   (positions and ids are gone): to re-import, edit the node in n8n or paste only that node.
4. Accepts one workflow, a list, or an API response (`{"data": [...]}`); `-` reads stdin.

## With n8n connected through MCP

- Ask for one workflow by id or name, not detailed listings of all of them.
- Executions: fetch only failed ones and the failing node, its error message and 1–3 sample
  items with the total ("312 items; sample: …"), not the full output of every node.
- If a tool returns a whole workflow, save it to a file and run it through `n8n_slim` before
  reasoning further.

## Proposing changes

- Code nodes: return only the new `jsCode` (or the changed fragment, with its line).
- Other nodes: name the node and the fields that change (`options.timeout: 10000 → 20000`), not
  the whole workflow.
- New nodes: that node's JSON alone, plus the connection to add (`A → New → B`).

## Secrets

`n8n_slim` replaces credentials with their names and redacts tokens in headers or URLs (Bearer,
JWT, WhatsApp `EAA…`, etc.). If a parameter shows `[REDACTADO]`, do not ask for the real value:
the change belongs in the n8n credential.
