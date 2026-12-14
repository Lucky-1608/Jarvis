# Native Windows engine v1

This upgrade extends jarvis/automation/desktop. No separate DesktopAgentTest Win32
C source was found in the supplied checkout or workspace. The existing C++ and Python
bridge were the implementation reference. The native interface is in-process.
There is no newly exposed IPC listener or elevated helper.

## Build and interface

From an isolated Windows x64 checkout with Visual Studio 2022 Build Tools, the Windows
SDK, UI Automation, D3D11, C++/WinRT and Python development dependencies installed,
run the following in PowerShell.

```powershell
Push-Location jarvis/automation/desktop/native
.\build.bat
if ($LASTEXITCODE -ne 0) { throw "Native build failed" }
Get-FileHash bin/jarvis_desktop.dll -Algorithm SHA256
Pop-Location
```

build.bat targets the VS 2022 BuildTools path. CMakeLists.txt includes both C++
translation units. Only the batch build was executed. Match the DLL to its source
before packaging. The tested SHA-256 is in [the report](../../../JARVIS_FINAL_WALKTHROUGH.md#archive). Authenticode
signing and packaged verification are still release gates.

| Boundary | Behavior |
| --- | --- |
| Python ctypes.CDLL to Win32 cdecl | The signatures are bound in native_engine.py:84-183. HWND values are pointer-sized identifiers passed via 64-bit integers. Use caller-owned buffers. |
| JSON and inspection | Wide-character JSON uses positive lengths or a negative required size. Python bounds allocation at 4,194,304 code units. Focus identity uses the UIA runtime ID. Tree traversal is capped at six levels and 80 nodes. |
| Keyboard | jarvis_send_utf16_unit rejects isolated surrogates. jarvis_send_utf16_surrogate_pair validates both units. Full SendInput counts are required. Virtual key and modifier releases are checked. UIPI failures must remain visible. |
| Mouse | Support motion, one or two clicks, left, middle or right button, wheel and drag with release. Gateway checks cursor or destination membership in the approved foreground window. No cross-window drag is authorized by this path. |
| Capture | GDI supports regions. jarvis_capture_monitor in capture.cpp:128 selects exact full-monitor bounds, backend 1 for DXGI and 2 for WGC. Caller supplies BGRA storage. Negative results are errors. No automatic backend switching. Maximum area is 33,554,432 pixels. |

## Typing path

1. Select the intended editable control and request owner-only GET /api/desktop/status.
   Use the selected HWND, PID and exact executable when available. The API permits
   a window, process or title hint. Approval also binds the observed PID, HWND,
   process, focused element and options. Generic keyboard tools require expected_hwnd.
2. Submit exactly one of text and stream_prompt to POST /api/desktop/type. Review
   the proposed operation in a trusted session, approve through the trust API and
   resubmit the same body plus approval_id. If the target changes, reselect it and
   request approval again. Do not let a model grant approval.
3. The streaming adapter forwards router deltas only into Notepad. It rejects known
   sensitive prompt patterns and interrupted or tool-call frames. It cannot classify
   all sensitive model output. Generate and validate sensitive material separately
   and use an explicitly reviewed literal operation. Do not stream sensitive work.
4. unicode_characters normalizes CRLF, preserves spaces and tabs, joins split UTF-16
   pairs and rejects malformed input. The queue holds 1 to 4,096 characters.
   The text limit is 100,000 input units. One producer and one consumer share one
   keyboard session. Send each accepted character once. Interruptions do not trigger
   an automatic restart. Repeated text in genuine model deltas is preserved.
5. Revalidate the foreground identity and UIA focus before each event. Password
   controls, unsupported targets and known terminal hosts are rejected. Enter and
   Tab are restricted to local Notepad and the identified VS Code editor. Matching
   VS Code accessibility labels is locale-sensitive. Avoid terminals and forms.
6. Observe started, progress every 25 characters and terminal events. Pause, resume
   and cancel via /api/desktop controls or desktop_typing_control. On emergency
   stop verify both native and global state. Read back the destination independently.
   Successful SendInput counts do not prove downstream acceptance.

| Profile | WPM | Sentence delay ms | Paragraph delay ms |
| --- | --- | --- | --- |
| Slow | 35 | 220 | 380 |
| Natural | 65 | 130 | 240 |
| Fast | 115 | 55 | 110 |
| Turbo | 240 | 15 | 30 |
| Custom defaults | 65 | 130 | 240 |

Overrides allow 10 to 600 WPM, 0 to 3,000 ms sentence delay and 0 to 5,000 ms
paragraph delay. Timing uses five characters per word. UIA and application latency
affect observed rates. No throughput benchmark was performed.

## Authorized acceptance

Use a disposable interactive desktop in a clean export. Close only test-owned documents.
Do not interact with other windows during the test. Verify there is no existing Notepad
host or active stop. With the Python path from the [test procedure](../../../JARVIS_FINAL_WALKTHROUGH.md#archive),
run the following command.

```powershell
$env:JARVIS_DESKTOP_ACCEPTANCE = "1"
try {
    & $python -m pytest -p no:cacheprovider -vv -rs tests/test_native_desktop_engine.py -k live_notepad
} finally {
    $env:JARVIS_DESKTOP_ACCEPTANCE = "0"
}
```

The harness requires a unique temporary marker, a fresh process, matching executable,
foreground window and UIA editor. Chrome uses one local textarea with an exact-match
title acknowledgment. The editors save only the verified temporary file. The second
chunk waits for evidence that typing began. The Notepad and Chrome checks passed.
VS Code exposed a button and received no input. Retry with an accessible test editor.
Never disable OS protections to make the test pass.

No screenshot of the user's desktop was collected. Verify capture using a disposable
display with a known pattern. Test geometry, mouse effects, shortcut failures, focus
loss and stop during active input on the target machine. UIA checks and input delivery
are separate OS operations. Foreground races and system-wide keyboard ownership
across multiple processes remain limitations.
