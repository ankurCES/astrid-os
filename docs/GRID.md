# Astrid Grid — phone as the mobile arm

The phone (tailscale host `vela-phone-1`, <your-phone-on-tailscale>) runs **astrid-arm**
(`/usr/bin/vela-agent serve`, started by rootfs init after tailscale/dropbear) listening on
TCP **7731** (also reachable via `ssh root@vela-phone-1`).

Auth: `TOKEN <token>` prefix, token in `/etc/vela/arm.conf`.

## Protocol (one line in, one JSON line out)
- `PING` → `{"ok":true,"service":"astrid-arm","node":"vela-phone-1"}`
- `STATUS` → device summary + active model
- `TASK <prompt>` → runs the local Astrid harness (`agent_run`, 6 steps, tools: shell,
  fetch, search, remember/recall, device, skills; session memory in
  `/run/vela-agent/session.md` and agent memory in `/run/vela-agent/memory.md`).
  Reply is spoken on the phone and shown in the caption banner (`[grid] prompt` / reply).
- `SAY <text>` → speak through phone speaker
- `DEVICE <action> [value]` → brightness/volume/wifi/model/timer/speak/skills...
- `HANDOFF <prompt>` → phone pushes the task to the upstream workstation Astrid
  (`upstream=` in `/etc/vela/arm.conf`, POST JSON `{"from":"astrid-phone","node":"vela-phone-1","prompt":...}`).

## Workstation side
`bin/grid.py ping|status|task <prompt>|say <text>|device <action> [value]|handoff <prompt>`
uses tailscale + the token from `build/rootfs/etc/vela/arm.conf`.

The bike: workstation Astrid (workstation session) hands tasks to the phone via `grid.py task ...`
or SSH; the phone's local harness executes device actions, web research, shell, and can hand
long reasoning back up with `HANDOFF`. Shared session history keeps voice + grid turns coherent.

Note: `/run` is tmpfs — session/memory survive until reboot; sustained memory needs a
writable state partition (planned).

## Workstation Astrid sessions from the phone
- arm commands: `ASTRID_CHATS` (bridge chats list → `/run/vela-astrid-chats`),
  `ASTRID_SESSION <id|local>` (writes `/run/astrid-session`), `ASTRID <text>` (send + poll reply).
- When `/run/astrid-session` is a session id, ai-runtimed T3 voice turns call the bridge
  directly (`vela-agent astrid <text>`), falling back to the local harness on failure.
- Control center: `[ astrid ]` tile opens the workstation session picker (local + bridge chats),
  `[ local brain ]` resets to the phone harness.
