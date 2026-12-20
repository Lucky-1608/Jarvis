//! Monotonic Stale-Action Fencing & LIFO Held-Input Release (DeskDive-inspired).
//!
//! Protects the local desktop against delayed cloud responses over Azure RTT:
//! - Stamps every observed desktop scene with monotonic `generation_id`,
//!   `observation_id`, and `scene_revision`.
//! - Rejects any incoming cloud action whose epoch drifted after the user
//!   switched windows, moved focus, pressed Esc x2, or nudged the mouse.
//! - Tracks held virtual keys and mouse buttons in a LIFO stack so disconnect,
//!   abort, or error immediately releases all held inputs in reverse order.

use serde_json::{json, Value};
use std::sync::{Mutex, OnceLock};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ExecutionEpoch {
    pub session_id: String,
    pub generation_id: u64,
    pub seq: u64,
    pub observation_id: u64,
    pub scene_revision: u64,
    pub foreground_hwnd: u64,
    pub focus_id: String,
}

impl Default for ExecutionEpoch {
    fn default() -> Self {
        Self {
            session_id: String::new(),
            generation_id: 1,
            seq: 0,
            observation_id: 0,
            scene_revision: 0,
            foreground_hwnd: 0,
            focus_id: String::new(),
        }
    }
}

impl ExecutionEpoch {
    pub fn to_json(&self) -> Value {
        json!({
            "protocol": "jarvis-protocol.v1",
            "session_id": self.session_id,
            "generation_id": self.generation_id,
            "seq": self.seq,
            "observation_id": self.observation_id,
            "scene_revision": self.scene_revision,
            "foreground_hwnd": self.foreground_hwnd,
            "focus_id": self.focus_id,
        })
    }
}

pub struct AuthorityGuard {
    state: Mutex<ExecutionEpoch>,
}

impl AuthorityGuard {
    pub fn new() -> Self {
        Self {
            state: Mutex::new(ExecutionEpoch::default()),
        }
    }

    pub fn snapshot(&self) -> ExecutionEpoch {
        self.state
            .lock()
            .map(|g| g.clone())
            .unwrap_or_default()
    }

    pub fn sync_session(&self, session_id: &str) -> ExecutionEpoch {
        let mut g = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !session_id.is_empty() && g.session_id != session_id {
            g.session_id = session_id.to_string();
            g.generation_id = g.generation_id.saturating_add(1);
            g.seq = 0;
        }
        g.clone()
    }

    /// Record a live foreground/focus observation; advances `scene_revision` if target changed.
    pub fn observe_scene(&self, foreground_hwnd: u64, focus_id: &str) -> ExecutionEpoch {
        let mut g = self.state.lock().unwrap_or_else(|e| e.into_inner());
        let changed = (foreground_hwnd > 0 && g.foreground_hwnd != foreground_hwnd)
            || (!focus_id.is_empty() && g.focus_id != focus_id);
        if foreground_hwnd > 0 {
            g.foreground_hwnd = foreground_hwnd;
        }
        if !focus_id.is_empty() {
            g.focus_id = focus_id.to_string();
        }
        g.observation_id = g.observation_id.saturating_add(1);
        if changed {
            g.scene_revision = g.scene_revision.saturating_add(1);
        }
        g.clone()
    }

    /// Invalidate all in-flight actions (e.g. Esc x2, mouse takeover, disconnect).
    pub fn bump_generation(&self) -> ExecutionEpoch {
        let mut g = self.state.lock().unwrap_or_else(|e| e.into_inner());
        g.generation_id = g.generation_id.saturating_add(1);
        g.scene_revision = g.scene_revision.saturating_add(1);
        g.clone()
    }

    /// Verify that an incoming cloud command's `epoch` matches our live scene.
    pub fn verify_fence(&self, params: &Value, live_hwnd: Option<u64>) -> Result<(), String> {
        let epoch_val = match params.get("epoch") {
            Some(v) if v.is_object() => v,
            _ => return Ok(()),
        };
        let mut g = self.state.lock().unwrap_or_else(|e| e.into_inner());

        if let Some(hwnd) = live_hwnd {
            if hwnd > 0 && g.foreground_hwnd > 0 && hwnd != g.foreground_hwnd {
                g.foreground_hwnd = hwnd;
                g.scene_revision = g.scene_revision.saturating_add(1);
            }
        }

        if let Some(sid) = epoch_val.get("session_id").and_then(|v| v.as_str()) {
            if !sid.is_empty() && !g.session_id.is_empty() && sid != g.session_id {
                return Err(format!(
                    "Stale action dropped: session_id mismatch ({} != {})",
                    sid, g.session_id
                ));
            }
        }
        if let Some(gen_id) = epoch_val.get("generation_id").and_then(|v| v.as_u64()) {
            if gen_id < g.generation_id {
                return Err(format!(
                    "Stale action dropped: generation_id {} superseded by {}",
                    gen_id, g.generation_id
                ));
            }
        }
        if let Some(rev) = epoch_val.get("scene_revision").and_then(|v| v.as_u64()) {
            if g.scene_revision > 0 && rev != g.scene_revision {
                return Err(format!(
                    "Stale action dropped: scene_revision {} != live {}",
                    rev, g.scene_revision
                ));
            }
        }
        if let Some(obs) = epoch_val.get("observation_id").and_then(|v| v.as_u64()) {
            if g.observation_id > 0 && obs > 0 && obs < g.observation_id {
                return Err(format!(
                    "Stale action dropped: observation_id {} < live {}",
                    obs, g.observation_id
                ));
            }
        }
        if let Some(seq) = epoch_val.get("seq").and_then(|v| v.as_u64()) {
            if seq > g.seq {
                g.seq = seq;
            }
        }
        Ok(())
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum HeldInput {
    Key(u16),
    MouseButton(u8), // 0 = left, 1 = right, 2 = middle
}

/// LIFO stack of currently pressed keys & mouse buttons.
/// Guarantees clean reverse-order release on disconnect, Esc x2, or error.
pub struct LifoInputStack {
    held: Mutex<Vec<HeldInput>>,
}

impl LifoInputStack {
    pub fn new() -> Self {
        Self {
            held: Mutex::new(Vec::new()),
        }
    }

    pub fn push(&self, item: HeldInput) {
        let mut g = self.held.lock().unwrap_or_else(|e| e.into_inner());
        g.push(item);
    }

    pub fn remove_last(&self, item: HeldInput) {
        let mut g = self.held.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(pos) = g.iter().rposition(|x| *x == item) {
            g.remove(pos);
        }
    }

    /// Pop all held inputs in strict LIFO order so the caller can emit UP events.
    pub fn drain_lifo(&self) -> Vec<HeldInput> {
        let mut g = self.held.lock().unwrap_or_else(|e| e.into_inner());
        let mut out = Vec::with_capacity(g.len());
        while let Some(item) = g.pop() {
            out.push(item);
        }
        out
    }

    pub fn len(&self) -> usize {
        self.held.lock().map(|g| g.len()).unwrap_or(0)
    }
}

static AUTHORITY: OnceLock<AuthorityGuard> = OnceLock::new();
static HELD_INPUTS: OnceLock<LifoInputStack> = OnceLock::new();

pub fn global_authority() -> &'static AuthorityGuard {
    AUTHORITY.get_or_init(AuthorityGuard::new)
}

pub fn global_held_inputs() -> &'static LifoInputStack {
    HELD_INPUTS.get_or_init(LifoInputStack::new)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stale_scene_revision_is_rejected() {
        let guard = AuthorityGuard::new();
        let e1 = guard.observe_scene(1001, "focus-a");
        assert_eq!(e1.scene_revision, 1);

        // Matching epoch passes
        let ok_params = json!({
            "epoch": {
                "generation_id": e1.generation_id,
                "scene_revision": e1.scene_revision,
                "observation_id": e1.observation_id,
                "seq": 1
            }
        });
        assert!(guard.verify_fence(&ok_params, Some(1001)).is_ok());

        // User switches window -> scene_revision bumps, old action must be dropped
        let err = guard.verify_fence(&ok_params, Some(2002)).unwrap_err();
        assert!(err.contains("scene_revision"));
    }

    #[test]
    fn bump_generation_invalidates_inflight_actions() {
        let guard = AuthorityGuard::new();
        let e1 = guard.observe_scene(500, "edit-1");
        let _ = guard.bump_generation();
        let stale = json!({
            "epoch": {
                "generation_id": e1.generation_id,
                "scene_revision": e1.scene_revision,
            }
        });
        assert!(guard.verify_fence(&stale, Some(500)).is_err());
    }

    #[test]
    fn lifo_input_stack_releases_in_reverse_order() {
        let stack = LifoInputStack::new();
        stack.push(HeldInput::Key(0x11)); // Ctrl
        stack.push(HeldInput::Key(0x10)); // Shift
        stack.push(HeldInput::MouseButton(0)); // Left mouse
        let released = stack.drain_lifo();
        assert_eq!(
            released,
            vec![
                HeldInput::MouseButton(0),
                HeldInput::Key(0x10),
                HeldInput::Key(0x11),
            ]
        );
        assert_eq!(stack.len(), 0);
    }
}
