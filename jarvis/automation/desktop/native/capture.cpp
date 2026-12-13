// Single-frame capture of an explicitly selected monitor. No backend switching on failure.
#include <windows.h>
#include <roapi.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <winrt/base.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "windowsapp.lib")

namespace {
using namespace winrt;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;

int copy_frame(ID3D11Device* device, ID3D11DeviceContext* context, ID3D11Texture2D* texture,
               UINT width, UINT height, BYTE* output) {
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    if (desc.Width != width || desc.Height != height ||
        desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM) return -3;
    desc.Usage = D3D11_USAGE_STAGING;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    desc.BindFlags = desc.MiscFlags = 0;
    com_ptr<ID3D11Texture2D> staging;
    check_hresult(device->CreateTexture2D(&desc, nullptr, staging.put()));
    context->CopyResource(staging.get(), texture);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    check_hresult(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped));
    const size_t stride = size_t(width) * 4;
    for (UINT row = 0; row < height; ++row) {
        memcpy(output + row * stride, static_cast<BYTE*>(mapped.pData) + row * mapped.RowPitch, stride);
    }
    context->Unmap(staging.get(), 0);
    return static_cast<int>(stride * height);
}

struct Apartment {
    HRESULT result = RoInitialize(RO_INIT_MULTITHREADED);
    ~Apartment() { if (SUCCEEDED(result)) RoUninitialize(); }
};

int capture(HMONITOR monitor, UINT width, UINT height, BYTE* output, bool useWgc) {
    Apartment apartment;
    check_hresult(apartment.result);
    com_ptr<IDXGIFactory1> factory;
    check_hresult(CreateDXGIFactory1(__uuidof(IDXGIFactory1), factory.put_void()));
    for (UINT i = 0; ; ++i) {
        com_ptr<IDXGIAdapter1> adapter;
        HRESULT hr = factory->EnumAdapters1(i, adapter.put());
        if (hr == DXGI_ERROR_NOT_FOUND) return -4;
        check_hresult(hr);
        for (UINT j = 0; ; ++j) {
            com_ptr<IDXGIOutput> display;
            hr = adapter->EnumOutputs(j, display.put());
            if (hr == DXGI_ERROR_NOT_FOUND) break;
            check_hresult(hr);
            DXGI_OUTPUT_DESC bounds{};
            check_hresult(display->GetDesc(&bounds));
            if (bounds.Monitor != monitor || !bounds.AttachedToDesktop) continue;

            com_ptr<ID3D11Device> device;
            com_ptr<ID3D11DeviceContext> context;
            check_hresult(D3D11CreateDevice(adapter.get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr,
                D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION,
                device.put(), nullptr, context.put()));
            if (!useWgc) {
                if (bounds.Rotation != DXGI_MODE_ROTATION_IDENTITY) return -5;
                com_ptr<IDXGIOutputDuplication> duplication;
                check_hresult(display.as<IDXGIOutput1>()->DuplicateOutput(device.get(), duplication.put()));
                DXGI_OUTDUPL_FRAME_INFO info{};
                com_ptr<IDXGIResource> resource;
                check_hresult(duplication->AcquireNextFrame(750, &info, resource.put()));
                struct FrameGuard {
                    IDXGIOutputDuplication* duplication;
                    ~FrameGuard() { duplication->ReleaseFrame(); }
                } guard{duplication.get()};
                if (info.ProtectedContentMaskedOut) return -6;
                return copy_frame(device.get(), context.get(), resource.as<ID3D11Texture2D>().get(),
                                  width, height, output);
            }

            if (!GraphicsCaptureSession::IsSupported()) return -7;
            auto interop = get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
            GraphicsCaptureItem item{nullptr};
            check_hresult(interop->CreateForMonitor(monitor, guid_of<GraphicsCaptureItem>(), put_abi(item)));
            auto size = item.Size();
            if (size.Width != int(width) || size.Height != int(height)) return -3;
            winrt::Windows::Foundation::IInspectable wrapper{nullptr};
            check_hresult(CreateDirect3D11DeviceFromDXGIDevice(device.as<IDXGIDevice>().get(),
                          reinterpret_cast<::IInspectable**>(put_abi(wrapper))));
            auto pool = Direct3D11CaptureFramePool::CreateFreeThreaded(wrapper.as<IDirect3DDevice>(),
                DirectXPixelFormat::B8G8R8A8UIntNormalized, 1, size);
            auto session = pool.CreateCaptureSession(item);
            struct CloseCapture {
                GraphicsCaptureSession& session;
                Direct3D11CaptureFramePool& pool;
                ~CloseCapture() {
                    try { session.Close(); } catch (...) {}
                    try { pool.Close(); } catch (...) {}
                }
            } close{session, pool};
            session.StartCapture();
            for (int wait = 0; wait < 75; ++wait) {
                if (auto frame = pool.TryGetNextFrame()) {
                    auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
                    com_ptr<ID3D11Texture2D> texture;
                    check_hresult(access->GetInterface(__uuidof(ID3D11Texture2D), texture.put_void()));
                    return copy_frame(device.get(), context.get(), texture.get(), width, height, output);
                }
                Sleep(10);
            }
            return -8;
        }
    }
}
} // namespace

extern "C" __declspec(dllexport) int __cdecl jarvis_capture_monitor(
    int x, int y, int width, int height, BYTE* output, int capacity, int backend) noexcept {
    if (!output || width <= 0 || height <= 0 || width > 16384 || height > 16384 ||
        int64_t(width)*height > 33554432 || capacity < width*height*4 ||
        (backend != 1 && backend != 2)) return -1;
    HMONITOR monitor = MonitorFromPoint({x,y}, MONITOR_DEFAULTTONULL);
    MONITORINFO info{sizeof(MONITORINFO)};
    if (!monitor || !GetMonitorInfoW(monitor, &info) ||
        info.rcMonitor.left != x || info.rcMonitor.top != y ||
        info.rcMonitor.right - x != width || info.rcMonitor.bottom - y != height) return -2;
    try {
        return capture(monitor, width, height, output, backend == 2);
    } catch (const winrt::hresult_error& error) {
        return error.code().value;
    } catch (...) {
        return -9;
    }
}
