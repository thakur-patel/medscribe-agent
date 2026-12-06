# Agent view: how the workflow is shown

Two shared parts feed every screen that draws the agents.

- **Manifest** (`web/src/agents/manifest.ts`): one entry per workflow step. Fields: `id` (the graph node id), `title`, `actor`, `kind` (`model`, `bounded_agent`, `code`, `human`), `description`, `reads`, `writes`, `edges` (next steps, with plain-words conditions and `loopBack`), optional `layout`, optional `role`.
- **Run store** (`web/src/agents/useRunTrace.ts`): `App` owns it. It reads the server's stream events once and keeps steps by pass, tool calls, a timed event list, the scenario and the draft. The compact flow (`components/FlowStrip.tsx`), the Agent view (`screens/AgentView.tsx`) and the Developer view (`agents/DevView.tsx`) only read it.

The graph shape (nodes and edges) comes from the server (`start.nodes`, `start.edges`, built from the compiled LangGraph). The manifest adds the words. A step the manifest does not know still renders as a generic box.

## Add a new agent or tool step
1. Backend: add the node to `create_c2_graph` and its name to `NODE_ORDER` in `src/medscribe/api/demo.py`. A test compares the stream edges with the compiled graph.
2. Add the id to `NodeId` in `web/src/types.ts`. The build then requires a manifest entry.
3. Add one entry to `MANIFEST` in `manifest.ts`, with its `edges` and conditions.
4. If the step has data worth showing, put it in the node's `summary` (`_node_summary` in `demo.py`) and read it in `agents/details.tsx` (`StepDetail`). Tool calls need nothing: `tool` events are attached to the node by name.

No screen needs redrawing. Placement in the Developer view is computed from the graph.

## Adding the Clinic view later
See `docs/agent-prompts/04-clinic-view.md`. The seams:
- `VIEWS` in `screens/AgentView.tsx`: add `{ id: "clinic", label: "Clinic view", component: ClinicView }`. The Developer | Clinic switcher appears once there are two entries, and the choice is kept in `localStorage`.
- A view receives `{ trace, selected, onSelect }`. The side panel and the selected step stay in `AgentView`.
- The manifest's `role` field is unused now. The Clinic view fills it (which staff member stands for a step).
