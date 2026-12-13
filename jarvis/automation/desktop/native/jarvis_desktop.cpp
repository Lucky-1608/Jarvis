// Jarvis OS — Production Native Windows Desktop Interaction Engine (C++ / Win32 / UIA / GDI)
// Implements verified SendInput Unicode typing (UTF-16 surrogate safe), multi-monitor mouse/screen
// coordinates, DPI awareness, target process/window/UIPI identity verification, and UI Automation
// focus/password inspection.

#include <windows.h>
#include <objbase.h>
#include <oleauto.h>
#include <uiautomation.h>
#include <dwmapi.h>
#include <psapi.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <sstream>
#include <iomanip>

#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "oleaut32.lib")
#pragma comment(lib, "uiautomationcore.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "dwmapi.lib")

namespace {

std::wstring escape_json(const std::wstring& s) {
    std::wstring out;
    out.reserve(s.size() + 16);
    for (wchar_t ch : s) {
        switch (ch) {
            case L'"': out += L"\\\""; break;
            case L'\\': out += L"\\\\"; break;
            case L'\b': out += L"\\b"; break;
            case L'\f': out += L"\\f"; break;
            case L'\n': out += L"\\n"; break;
            case L'\r': out += L"\\r"; break;
            case L'\t': out += L"\\t"; break;
            default:
                if (ch < 0x20) {
                    wchar_t buf[8];
                    swprintf_s(buf, L"\\u%04x", (unsigned int)ch);
                    out += buf;
                } else {
                    out += ch;
                }
                break;
        }
    }
    return out;
}

int write_wstring_buf(const std::wstring& src, wchar_t* out_buf, int buf_len) {
    if (!out_buf || buf_len <= 0) return -1;
    size_t copy_len = src.size();
    if (copy_len >= (size_t)buf_len) {
        out_buf[0] = L'\0';
        return copy_len < INT_MAX ? -static_cast<int>(copy_len + 1) : -1;
    }
    wmemcpy(out_buf, src.c_str(), copy_len);
    out_buf[copy_len] = L'\0';
    return (int)copy_len;
}

std::wstring get_process_name_by_pid(DWORD pid) {
    if (pid == 0) return L"";
    HANDLE hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!hProc) return L"";
    std::vector<wchar_t> path(512);
    std::wstring result;
    while (path.size() <= 32768) {
        DWORD size = static_cast<DWORD>(path.size());
        if (QueryFullProcessImageNameW(hProc, 0, path.data(), &size)) {
            std::wstring full(path.data(), size);
            result = full.substr(full.find_last_of(L"\\/") + 1);
            break;
        }
        if (GetLastError() != ERROR_INSUFFICIENT_BUFFER) break;
        path.resize(path.size() * 2);
    }
    CloseHandle(hProc);
    return result;
}

bool is_process_elevated(DWORD pid) {
    HANDLE hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!hProc) return true; // Assume elevated/protected if access is denied (UIPI boundary)
    HANDLE hToken = nullptr;
    bool elevated = true;
    if (OpenProcessToken(hProc, TOKEN_QUERY, &hToken)) {
        TOKEN_ELEVATION elev{};
        DWORD retLen = 0;
        if (GetTokenInformation(hToken, TokenElevation, &elev, sizeof(elev), &retLen)) {
            elevated = elev.TokenIsElevated != 0;
        }
        CloseHandle(hToken);
    }
    CloseHandle(hProc);
    return elevated;
}

std::wstring get_window_title(HWND hwnd) {
    int len = GetWindowTextLengthW(hwnd);
    if (len <= 0) return L"";
    std::wstring title((size_t)len + 1, L'\0');
    int actual = GetWindowTextW(hwnd, &title[0], len + 1);
    title.resize((size_t)(actual > 0 ? actual : 0));
    return title;
}

std::wstring get_window_class(HWND hwnd) {
    wchar_t cls[256] = {0};
    int actual = GetClassNameW(hwnd, cls, 256);
    return std::wstring(cls, (size_t)(actual > 0 ? actual : 0));
}

struct EnumMonCtx {
    std::wstringstream ss;
    int count = 0;
};

BOOL CALLBACK monitor_enum_proc(HMONITOR hMon, HDC, LPRECT, LPARAM lParam) {
    auto* ctx = reinterpret_cast<EnumMonCtx*>(lParam);
    MONITORINFOEXW mi{};
    mi.cbSize = sizeof(mi);
    if (GetMonitorInfoW(hMon, &mi)) {
        if (ctx->count > 0) ctx->ss << L",";
        ctx->ss << L"{\"index\":" << ctx->count
                << L",\"device\":\"" << escape_json(mi.szDevice) << L"\""
                << L",\"primary\":" << ((mi.dwFlags & MONITORINFOF_PRIMARY) ? L"true" : L"false")
                << L",\"left\":" << mi.rcMonitor.left
                << L",\"top\":" << mi.rcMonitor.top
                << L",\"right\":" << mi.rcMonitor.right
                << L",\"bottom\":" << mi.rcMonitor.bottom
                << L",\"width\":" << (mi.rcMonitor.right - mi.rcMonitor.left)
                << L",\"height\":" << (mi.rcMonitor.bottom - mi.rcMonitor.top)
                << L"}";
        ctx->count++;
    }
    return TRUE;
}

struct EnumWinCtx {
    std::wstringstream ss;
    int count = 0;
};

BOOL CALLBACK window_enum_proc(HWND hwnd, LPARAM lParam) {
    if (!IsWindowVisible(hwnd)) return TRUE;
    // Skip cloaked UWP/system windows
    BOOL cloaked = FALSE;
    DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, &cloaked, sizeof(cloaked));
    if (cloaked) return TRUE;

    std::wstring title = get_window_title(hwnd);
    if (title.empty()) return TRUE;

    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    std::wstring proc = get_process_name_by_pid(pid);
    std::wstring cls = get_window_class(hwnd);
    RECT rc{};
    GetWindowRect(hwnd, &rc);

    auto* ctx = reinterpret_cast<EnumWinCtx*>(lParam);
    if (ctx->count > 0) ctx->ss << L",";
    ctx->ss << L"{\"hwnd\":" << (uint64_t)(uintptr_t)hwnd
            << L",\"pid\":" << pid
            << L",\"process\":\"" << escape_json(proc) << L"\""
            << L",\"class_name\":\"" << escape_json(cls) << L"\""
            << L",\"title\":\"" << escape_json(title) << L"\""
            << L",\"left\":" << rc.left
            << L",\"top\":" << rc.top
            << L",\"width\":" << (rc.right - rc.left)
            << L",\"height\":" << (rc.bottom - rc.top)
            << L",\"minimized\":" << (IsIconic(hwnd) ? L"true" : L"false")
            << L",\"maximized\":" << (IsZoomed(hwnd) ? L"true" : L"false")
            << L"}";
    ctx->count++;
    return TRUE;
}

struct ComInitGuard {
    bool initialized = false;
    ComInitGuard() {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        if (SUCCEEDED(hr)) initialized = true;
    }
    ~ComInitGuard() {
        if (initialized) CoUninitialize();
    }
};

void walk_uia_tree(
    IUIAutomation* uia,
    IUIAutomationTreeWalker* walker,
    IUIAutomationElement* elem,
    int depth,
    int max_depth,
    int& node_count,
    int max_nodes,
    std::wstringstream& ss
) {
    if (!elem || depth > max_depth || node_count >= max_nodes) return;

    BSTR bName = nullptr;
    BSTR bAutoId = nullptr;
    BSTR bClass = nullptr;
    CONTROLTYPEID ctype = 0;
    BOOL isPassword = FALSE;
    BOOL isEnabled = TRUE;
    RECT rc{};

    elem->get_CurrentName(&bName);
    elem->get_CurrentAutomationId(&bAutoId);
    elem->get_CurrentClassName(&bClass);
    elem->get_CurrentControlType(&ctype);
    elem->get_CurrentIsPassword(&isPassword);
    elem->get_CurrentIsEnabled(&isEnabled);
    elem->get_CurrentBoundingRectangle(&rc);

    std::wstring name = bName ? bName : L"";
    std::wstring autoId = bAutoId ? bAutoId : L"";
    std::wstring cls = bClass ? bClass : L"";
    if (bName) SysFreeString(bName);
    if (bAutoId) SysFreeString(bAutoId);
    if (bClass) SysFreeString(bClass);

    if (node_count > 0) ss << L",";
    ss << L"{\"depth\":" << depth
       << L",\"control_type\":" << (long)ctype
       << L",\"name\":\"" << escape_json(name) << L"\""
       << L",\"automation_id\":\"" << escape_json(autoId) << L"\""
       << L",\"class_name\":\"" << escape_json(cls) << L"\""
       << L",\"is_password\":" << (isPassword ? L"true" : L"false")
       << L",\"is_enabled\":" << (isEnabled ? L"true" : L"false")
       << L",\"rect\":{\"left\":" << rc.left << L",\"top\":" << rc.top
       << L",\"right\":" << rc.right << L",\"bottom\":" << rc.bottom << L"}"
       << L"}";
    node_count++;

    if (depth == max_depth || node_count >= max_nodes) return;

    IUIAutomationElement* child = nullptr;
    if (SUCCEEDED(walker->GetFirstChildElement(elem, &child)) && child) {
        while (child && node_count < max_nodes) {
            walk_uia_tree(uia, walker, child, depth + 1, max_depth, node_count, max_nodes, ss);
            IUIAutomationElement* next = nullptr;
            walker->GetNextSiblingElement(child, &next);
            child->Release();
            child = next;
        }
        if (child) child->Release();
    }
}

void map_to_virtual_desktop(int x, int y, LONG& out_dx, LONG& out_dy) {
    int vx = GetSystemMetrics(SM_XVIRTUALSCREEN);
    int vy = GetSystemMetrics(SM_YVIRTUALSCREEN);
    int vw = GetSystemMetrics(SM_CXVIRTUALSCREEN);
    int vh = GetSystemMetrics(SM_CYVIRTUALSCREEN);
    if (vw <= 1) vw = GetSystemMetrics(SM_CXSCREEN);
    if (vh <= 1) vh = GetSystemMetrics(SM_CYSCREEN);
    out_dx = (LONG)(((double)(x - vx) * 65535.0) / (double)(vw - 1));
    out_dy = (LONG)(((double)(y - vy) * 65535.0) / (double)(vh - 1));
}

bool find_uia_element_rect(
    IUIAutomationTreeWalker* walker,
    IUIAutomationElement* elem,
    const std::wstring& needle_lower,
    int depth,
    int max_depth,
    int& visited,
    RECT& out_rect
) {
    if (!elem || depth > max_depth || visited >= 140) return false;
    visited++;

    BSTR bName = nullptr;
    BSTR bAutoId = nullptr;
    BOOL isEnabled = TRUE;
    RECT rc{};
    elem->get_CurrentName(&bName);
    elem->get_CurrentAutomationId(&bAutoId);
    elem->get_CurrentIsEnabled(&isEnabled);
    elem->get_CurrentBoundingRectangle(&rc);

    std::wstring name = bName ? bName : L"";
    std::wstring autoId = bAutoId ? bAutoId : L"";
    if (bName) SysFreeString(bName);
    if (bAutoId) SysFreeString(bAutoId);

    auto to_lower = [](std::wstring s) {
        for (auto& ch : s) {
            if (ch >= L'A' && ch <= L'Z') ch = (wchar_t)(ch - L'A' + L'a');
        }
        return s;
    };

    if (isEnabled && (rc.right > rc.left) && (rc.bottom > rc.top)) {
        if (to_lower(name).find(needle_lower) != std::wstring::npos ||
            to_lower(autoId).find(needle_lower) != std::wstring::npos) {
            out_rect = rc;
            return true;
        }
    }

    if (depth == max_depth) return false;
    IUIAutomationElement* child = nullptr;
    if (SUCCEEDED(walker->GetFirstChildElement(elem, &child)) && child) {
        while (child && visited < 140) {
            if (find_uia_element_rect(walker, child, needle_lower, depth + 1, max_depth, visited, out_rect)) {
                child->Release();
                return true;
            }
            IUIAutomationElement* next = nullptr;
            walker->GetNextSiblingElement(child, &next);
            child->Release();
            child = next;
        }
        if (child) child->Release();
    }
    return false;
}

} // namespace

extern "C" {

__declspec(dllexport) int __cdecl jarvis_init_dpi_awareness() {
    if (SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)) {
        return 1;
    }
    return SetProcessDPIAware() ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_get_monitors(wchar_t* json_buf, int buf_len) {
    EnumMonCtx ctx;
    ctx.ss << L"[";
    EnumDisplayMonitors(nullptr, nullptr, monitor_enum_proc, reinterpret_cast<LPARAM>(&ctx));
    ctx.ss << L"]";
    return write_wstring_buf(ctx.ss.str(), json_buf, buf_len);
}

__declspec(dllexport) int __cdecl jarvis_get_foreground_info(wchar_t* json_buf, int buf_len) {
    HWND hwnd = GetForegroundWindow();
    if (!hwnd) {
        return write_wstring_buf(L"{\"hwnd\":0}", json_buf, buf_len);
    }
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    std::wstring proc = get_process_name_by_pid(pid);
    std::wstring title = get_window_title(hwnd);
    std::wstring cls = get_window_class(hwnd);
    bool elevated = is_process_elevated(pid);
    RECT rc{};
    GetWindowRect(hwnd, &rc);

    std::wstringstream ss;
    ss << L"{\"hwnd\":" << (uint64_t)(uintptr_t)hwnd
       << L",\"pid\":" << pid
       << L",\"process\":\"" << escape_json(proc) << L"\""
       << L",\"class_name\":\"" << escape_json(cls) << L"\""
       << L",\"title\":\"" << escape_json(title) << L"\""
       << L",\"elevated\":" << (elevated ? L"true" : L"false")
       << L",\"left\":" << rc.left
       << L",\"top\":" << rc.top
       << L",\"width\":" << (rc.right - rc.left)
       << L",\"height\":" << (rc.bottom - rc.top)
       << L"}";
    return write_wstring_buf(ss.str(), json_buf, buf_len);
}

__declspec(dllexport) int __cdecl jarvis_enumerate_windows(wchar_t* json_buf, int buf_len) {
    EnumWinCtx ctx;
    ctx.ss << L"[";
    EnumWindows(window_enum_proc, reinterpret_cast<LPARAM>(&ctx));
    ctx.ss << L"]";
    return write_wstring_buf(ctx.ss.str(), json_buf, buf_len);
}

__declspec(dllexport) int __cdecl jarvis_activate_window(uint64_t hwnd_val) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_val));
    if (!IsWindow(hwnd)) return 0;
    if (IsIconic(hwnd)) {
        ShowWindow(hwnd, SW_RESTORE);
    }
    return SetForegroundWindow(hwnd) && GetForegroundWindow() == hwnd ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_position_window(uint64_t hwnd_val, int x, int y, int width, int height) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_val));
    if (!IsWindow(hwnd)) return 0;
    if (IsIconic(hwnd) || IsZoomed(hwnd)) {
        ShowWindow(hwnd, SW_RESTORE);
    }
    return SetWindowPos(hwnd, nullptr, x, y, width, height, SWP_NOZORDER | SWP_NOACTIVATE) ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_close_window(uint64_t hwnd_val) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_val));
    if (!IsWindow(hwnd)) return 0;
    return PostMessageW(hwnd, WM_CLOSE, 0, 0) ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_get_focused_element_info(wchar_t* json_buf, int buf_len) {
    ComInitGuard com;
    IUIAutomation* uia = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_CUIAutomation, nullptr, CLSCTX_INPROC_SERVER, IID_IUIAutomation, (void**)&uia);
    if (FAILED(hr) || !uia) {
        return write_wstring_buf(L"{\"available\":false}", json_buf, buf_len);
    }
    IUIAutomationElement* elem = nullptr;
    hr = uia->GetFocusedElement(&elem);
    if (FAILED(hr) || !elem) {
        uia->Release();
        return write_wstring_buf(L"{\"available\":false}", json_buf, buf_len);
    }

    BSTR bName = nullptr;
    BSTR bAutoId = nullptr;
    BSTR bClass = nullptr;
    CONTROLTYPEID ctype = 0;
    BOOL isPassword = FALSE;
    BOOL isEnabled = TRUE;
    RECT rc{};

    elem->get_CurrentName(&bName);
    elem->get_CurrentAutomationId(&bAutoId);
    elem->get_CurrentClassName(&bClass);
    elem->get_CurrentControlType(&ctype);
    elem->get_CurrentIsPassword(&isPassword);
    elem->get_CurrentIsEnabled(&isEnabled);
    elem->get_CurrentBoundingRectangle(&rc);

    std::wstring name = bName ? bName : L"";
    std::wstring autoId = bAutoId ? bAutoId : L"";
    std::wstring cls = bClass ? bClass : L"";
    if (bName) SysFreeString(bName);
    if (bAutoId) SysFreeString(bAutoId);
    if (bClass) SysFreeString(bClass);

    SAFEARRAY* runtimeId = nullptr;
    std::wstringstream identity;
    if (SUCCEEDED(elem->GetRuntimeId(&runtimeId)) && runtimeId) {
        LONG lo = 0, hi = -1;
        if (SUCCEEDED(SafeArrayGetLBound(runtimeId, 1, &lo)) &&
            SUCCEEDED(SafeArrayGetUBound(runtimeId, 1, &hi)) &&
            hi >= lo && hi - lo < 128) {
            for (LONG i = lo; i <= hi; ++i) {
                int part = 0;
                if (FAILED(SafeArrayGetElement(runtimeId, &i, &part))) {
                    identity.str(L"");
                    break;
                }
                identity << part << L".";
            }
        }
        SafeArrayDestroy(runtimeId);
    }
    BOOL hasFocus = FALSE;
    const bool safeFocus = SUCCEEDED(elem->get_CurrentHasKeyboardFocus(&hasFocus)) && hasFocus &&
        SUCCEEDED(elem->get_CurrentIsPassword(&isPassword)) &&
        SUCCEEDED(elem->get_CurrentIsEnabled(&isEnabled));
    elem->Release();
    uia->Release();

    std::wstringstream ss;
    ss << L"{\"available\":" << (safeFocus ? L"true" : L"false")
       << L",\"focus_id\":\"" << identity.str() << L"\""
       << L",\"control_type\":" << (long)ctype
       << L",\"name\":\"" << escape_json(name) << L"\""
       << L",\"automation_id\":\"" << escape_json(autoId) << L"\""
       << L",\"class_name\":\"" << escape_json(cls) << L"\""
       << L",\"is_password\":" << (isPassword ? L"true" : L"false")
       << L",\"is_enabled\":" << (isEnabled ? L"true" : L"false")
       << L",\"rect\":{\"left\":" << rc.left << L",\"top\":" << rc.top
       << L",\"right\":" << rc.right << L",\"bottom\":" << rc.bottom << L"}"
       << L"}";
    return write_wstring_buf(ss.str(), json_buf, buf_len);
}

__declspec(dllexport) int __cdecl jarvis_inspect_uia_tree(uint64_t hwnd_val, int max_depth, wchar_t* json_buf, int buf_len) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_val));
    if (!hwnd) hwnd = GetForegroundWindow();
    if (!IsWindow(hwnd)) return write_wstring_buf(L"[]", json_buf, buf_len);

    ComInitGuard com;
    IUIAutomation* uia = nullptr;
    if (FAILED(CoCreateInstance(CLSID_CUIAutomation, nullptr, CLSCTX_INPROC_SERVER, IID_IUIAutomation, (void**)&uia)) || !uia) {
        return write_wstring_buf(L"[]", json_buf, buf_len);
    }
    IUIAutomationElement* root = nullptr;
    IUIAutomationTreeWalker* walker = nullptr;
    std::wstringstream ss;
    ss << L"[";
    if (SUCCEEDED(uia->ElementFromHandle(hwnd, &root)) && root && SUCCEEDED(uia->get_ControlViewWalker(&walker)) && walker) {
        int node_count = 0;
        walk_uia_tree(uia, walker, root, 0, max_depth < 1 ? 1 : (max_depth > 6 ? 6 : max_depth), node_count, 80, ss);
    }
    ss << L"]";
    if (walker) walker->Release();
    if (root) root->Release();
    uia->Release();
    return write_wstring_buf(ss.str(), json_buf, buf_len);
}

__declspec(dllexport) int __cdecl jarvis_send_utf16_unit(uint16_t code_unit) {
    INPUT inputs[2]{};
    inputs[0].type = INPUT_KEYBOARD;
    inputs[0].ki.wVk = 0;
    inputs[0].ki.wScan = code_unit;
    inputs[0].ki.dwFlags = KEYEVENTF_UNICODE;

    inputs[1].type = INPUT_KEYBOARD;
    inputs[1].ki.wVk = 0;
    inputs[1].ki.wScan = code_unit;
    inputs[1].ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;

    if (code_unit >= 0xD800 && code_unit <= 0xDFFF) return 0;
    UINT sent = SendInput(2, inputs, sizeof(INPUT));
    return sent == 2 ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_send_utf16_surrogate_pair(uint16_t high_surrogate, uint16_t low_surrogate) {
    if (high_surrogate < 0xD800 || high_surrogate > 0xDBFF ||
        low_surrogate < 0xDC00 || low_surrogate > 0xDFFF) return 0;
    INPUT inputs[4]{};
    inputs[0].type = INPUT_KEYBOARD;
    inputs[0].ki.wScan = high_surrogate;
    inputs[0].ki.dwFlags = KEYEVENTF_UNICODE;

    inputs[1].type = INPUT_KEYBOARD;
    inputs[1].ki.wScan = low_surrogate;
    inputs[1].ki.dwFlags = KEYEVENTF_UNICODE;

    inputs[2].type = INPUT_KEYBOARD;
    inputs[2].ki.wScan = high_surrogate;
    inputs[2].ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;

    inputs[3].type = INPUT_KEYBOARD;
    inputs[3].ki.wScan = low_surrogate;
    inputs[3].ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;

    UINT sent = SendInput(4, inputs, sizeof(INPUT));
    return sent == 4 ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_send_virtual_key(uint16_t vk, int is_keyup) {
    INPUT input{};
    input.type = INPUT_KEYBOARD;
    input.ki.wVk = vk;
    input.ki.wScan = (WORD)MapVirtualKeyW(vk, MAPVK_VK_TO_VSC);
    input.ki.dwFlags = is_keyup ? KEYEVENTF_KEYUP : 0;
    UINT sent = SendInput(1, &input, sizeof(INPUT));
    return sent == 1 ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_mouse_button(int button, int released) {
    if (button < 0 || button > 2) return 0;
    const DWORD down[] = { MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_MIDDLEDOWN };
    const DWORD up[] = { MOUSEEVENTF_LEFTUP, MOUSEEVENTF_RIGHTUP, MOUSEEVENTF_MIDDLEUP };
    INPUT event{};
    event.type = INPUT_MOUSE;
    event.mi.dwFlags = released ? up[button] : down[button];
    return SendInput(1, &event, sizeof(INPUT)) == 1;
}

__declspec(dllexport) int __cdecl jarvis_send_mouse_move(int x, int y) {
    if (!MonitorFromPoint(POINT{x, y}, MONITOR_DEFAULTTONULL)) return 0;
    LONG dx = 0, dy = 0;
    map_to_virtual_desktop(x, y, dx, dy);
    INPUT input{};
    input.type = INPUT_MOUSE;
    input.mi.dx = dx;
    input.mi.dy = dy;
    input.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK;
    UINT sent = SendInput(1, &input, sizeof(INPUT));
    return sent == 1 ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_send_mouse_click(int x, int y, int button, int clicks) {
    if (x != -2147483648 && y != -2147483648) {
        if (!jarvis_send_mouse_move(x, y)) return 0;
        Sleep(10);
    }
    DWORD downFlag = MOUSEEVENTF_LEFTDOWN;
    DWORD upFlag = MOUSEEVENTF_LEFTUP;
    if (button == 1) {
        downFlag = MOUSEEVENTF_RIGHTDOWN;
        upFlag = MOUSEEVENTF_RIGHTUP;
    } else if (button == 2) {
        downFlag = MOUSEEVENTF_MIDDLEDOWN;
        upFlag = MOUSEEVENTF_MIDDLEUP;
    }
    int count = clicks < 1 ? 1 : (clicks > 3 ? 3 : clicks);
    for (int i = 0; i < count; i++) {
        INPUT inputs[2]{};
        inputs[0].type = INPUT_MOUSE;
        inputs[0].mi.dwFlags = downFlag;
        inputs[1].type = INPUT_MOUSE;
        inputs[1].mi.dwFlags = upFlag;
        UINT sent = SendInput(2, inputs, sizeof(INPUT));
        if (sent != 2) return 0;
        if (i + 1 < count) Sleep(40);
    }
    return 1;
}

__declspec(dllexport) int __cdecl jarvis_send_mouse_scroll(int delta) {
    INPUT input{};
    input.type = INPUT_MOUSE;
    input.mi.dwFlags = MOUSEEVENTF_WHEEL;
    input.mi.mouseData = (DWORD)delta;
    UINT sent = SendInput(1, &input, sizeof(INPUT));
    return sent == 1 ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_get_cursor_pos(int* out_x, int* out_y) {
    if (!out_x || !out_y) return 0;
    POINT pt{};
    if (!GetCursorPos(&pt)) return 0;
    *out_x = (int)pt.x;
    *out_y = (int)pt.y;
    return 1;
}

__declspec(dllexport) int __cdecl jarvis_send_mouse_move_smooth(int target_x, int target_y, int steps, int step_delay_ms) {
    POINT start{};
    if (!GetCursorPos(&start)) {
        return jarvis_send_mouse_move(target_x, target_y);
    }
    int n = steps < 1 ? 1 : (steps > 120 ? 120 : steps);
    int delay = step_delay_ms < 0 ? 0 : (step_delay_ms > 50 ? 50 : step_delay_ms);
    for (int i = 1; i <= n; i++) {
        double t = (double)i / (double)n;
        // Smoothstep ease-in-out
        double eased = t * t * (3.0 - 2.0 * t);
        int cur_x = (int)(start.x + (target_x - start.x) * eased);
        int cur_y = (int)(start.y + (target_y - start.y) * eased);
        if (!jarvis_send_mouse_move(cur_x, cur_y)) return 0;
        if (delay > 0 && i < n) Sleep((DWORD)delay);
    }
    return 1;
}

__declspec(dllexport) int __cdecl jarvis_send_mouse_drag(
    int start_x, int start_y, int end_x, int end_y, int button, int steps, int step_delay_ms
) {
    DWORD downFlag = MOUSEEVENTF_LEFTDOWN;
    DWORD upFlag = MOUSEEVENTF_LEFTUP;
    if (button == 1) {
        downFlag = MOUSEEVENTF_RIGHTDOWN;
        upFlag = MOUSEEVENTF_RIGHTUP;
    } else if (button == 2) {
        downFlag = MOUSEEVENTF_MIDDLEDOWN;
        upFlag = MOUSEEVENTF_MIDDLEUP;
    }

    if (!jarvis_send_mouse_move(start_x, start_y)) return 0;
    Sleep(15);

    INPUT down{};
    down.type = INPUT_MOUSE;
    down.mi.dwFlags = downFlag;
    if (SendInput(1, &down, sizeof(INPUT)) != 1) return 0;
    Sleep(20);

    int moved = jarvis_send_mouse_move_smooth(end_x, end_y, steps < 4 ? 16 : steps, step_delay_ms < 1 ? 8 : step_delay_ms);
    Sleep(20);

    INPUT up{};
    up.type = INPUT_MOUSE;
    up.mi.dwFlags = upFlag;
    UINT released = SendInput(1, &up, sizeof(INPUT));
    return (moved && released == 1) ? 1 : 0;
}

__declspec(dllexport) int __cdecl jarvis_click_uia_element(
    uint64_t hwnd_val, const wchar_t* name_substr, int button, int clicks
) {
    if (!name_substr || !name_substr[0]) return 0;
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_val));
    if (!hwnd) hwnd = GetForegroundWindow();
    if (!IsWindow(hwnd)) return 0;

    std::wstring needle(name_substr);
    for (auto& ch : needle) {
        if (ch >= L'A' && ch <= L'Z') ch = (wchar_t)(ch - L'A' + L'a');
    }

    ComInitGuard com;
    IUIAutomation* uia = nullptr;
    if (FAILED(CoCreateInstance(CLSID_CUIAutomation, nullptr, CLSCTX_INPROC_SERVER, IID_IUIAutomation, (void**)&uia)) || !uia) {
        return 0;
    }

    IUIAutomationElement* root = nullptr;
    IUIAutomationTreeWalker* walker = nullptr;
    RECT target{};
    bool found = false;
    if (SUCCEEDED(uia->ElementFromHandle(hwnd, &root)) && root && SUCCEEDED(uia->get_ControlViewWalker(&walker)) && walker) {
        int visited = 0;
        found = find_uia_element_rect(walker, root, needle, 0, 5, visited, target);
    }
    if (walker) walker->Release();
    if (root) root->Release();
    uia->Release();

    if (!found) return 0;
    int cx = (target.left + target.right) / 2;
    int cy = (target.top + target.bottom) / 2;
    return jarvis_send_mouse_click(cx, cy, button, clicks);
}

__declspec(dllexport) int __cdecl jarvis_get_clipboard_text(wchar_t* out_buf, int buf_len) {
    if (!out_buf || buf_len <= 0) return -1;
    if (!OpenClipboard(nullptr)) return 0;
    int written = 0;
    HANDLE hData = GetClipboardData(CF_UNICODETEXT);
    if (hData) {
        const wchar_t* text = static_cast<const wchar_t*>(GlobalLock(hData));
        if (text) {
            written = write_wstring_buf(std::wstring(text), out_buf, buf_len);
            GlobalUnlock(hData);
        }
    }
    CloseClipboard();
    return written;
}

__declspec(dllexport) int __cdecl jarvis_capture_screen_bgra(int x, int y, int width, int height, uint8_t* out_buf, int max_bytes) {
    if (!out_buf || width <= 0 || height <= 0) return -1;
    if (width > 16384 || height > 16384 || int64_t(width) * height > 33554432) return -2;
    int required = width * height * 4;
    if (max_bytes < required) return -2;

    HDC hScreen = GetDC(nullptr);
    if (!hScreen) return -3;
    HDC hMem = CreateCompatibleDC(hScreen);
    HBITMAP hBmp = CreateCompatibleBitmap(hScreen, width, height);
    if (!hMem || !hBmp) {
        if (hBmp) DeleteObject(hBmp);
        if (hMem) DeleteDC(hMem);
        ReleaseDC(nullptr, hScreen);
        return -4;
    }

    HGDIOBJ oldObj = SelectObject(hMem, hBmp);
    BOOL ok = BitBlt(hMem, 0, 0, width, height, hScreen, x, y, SRCCOPY | CAPTUREBLT);
    SelectObject(hMem, oldObj);

    if (ok) {
        BITMAPINFO bmi{};
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = width;
        bmi.bmiHeader.biHeight = -height; // Top-down DIB
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;
        int lines = GetDIBits(hMem, hBmp, 0, (UINT)height, out_buf, &bmi, DIB_RGB_COLORS);
        if (lines != height) ok = FALSE;
    }

    DeleteObject(hBmp);
    DeleteDC(hMem);
    ReleaseDC(nullptr, hScreen);
    return ok ? required : -5;
}

} // extern "C"
