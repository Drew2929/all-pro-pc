// NFL Prime Time test helper: off unless --npt_test_dir=<folder> is given. Frame rate log (fps.txt), pictures of this
// game's own window (shot_*.bmp) and a scripted controller (pad.txt: "A 100", "wait 500", "LY 1 800", ...).
#include "npt_test.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include <rex/cvar.h>
#include <rex/input/input_driver.h>
#include <rex/input/input_system.h>
#include <rex/logging/macros.h>
#include <rex/runtime.h>
#include <rex/memory/utils.h>
#include <rex/system/kernel_state.h>
#include <windows.h>
#include <audiopolicy.h>
#include <endpointvolume.h>
#include <mmdeviceapi.h>
#include <wrl/client.h>
#include <rex/audio/flags.h>

REXCVAR_DEFINE_STRING(npt_test_dir, "", "NPT", "Testing: folder for the frame rate log, pictures and pad.txt (empty: off)");
REXCVAR_DEFINE_INT32(npt_shot_burst, 1, "NPT", "Testing: so many pictures one right after the other each time");
REXCVAR_DEFINE_INT32(npt_shot_every, 0, "NPT", "Testing: a picture every this many seconds (0: only when shot.txt appears)");

namespace {
using namespace rex;
using Clock = std::chrono::steady_clock;
std::filesystem::path g_dir;
std::mutex g_mutex;
std::vector<float> g_ms;
Clock::time_point g_last{}, g_start = Clock::now();
std::atomic<uint64_t> g_frames{0};

BOOL CALLBACK Pick(HWND h, LPARAM out) {
  DWORD pid = 0;
  GetWindowThreadProcessId(h, &pid);
  RECT r;
  if (pid == GetCurrentProcessId() && IsWindowVisible(h) && GetClientRect(h, &r) && r.right > 600) {
    *reinterpret_cast<HWND*>(out) = h;
    return FALSE;
  }
  return TRUE;
}

void Shot(int n) {
  HWND h = nullptr;
  EnumWindows(Pick, reinterpret_cast<LPARAM>(&h));
  if (!h) return;
  RECT r;
  GetClientRect(h, &r);
  const int w = r.right, t = r.bottom, W = std::min(w, t * 16 / 9), H = t, X = (w - W) / 2;  // the 16:9 middle, full size
  HDC screen = GetDC(nullptr), a = CreateCompatibleDC(screen), b = CreateCompatibleDC(screen);
  HBITMAP full = CreateCompatibleBitmap(screen, w, t);
  BITMAPINFO info{};
  info.bmiHeader = {sizeof(BITMAPINFOHEADER), W, H, 1, 24, BI_RGB};
  void* bits = nullptr;
  HBITMAP half = CreateDIBSection(screen, &info, DIB_RGB_COLORS, &bits, nullptr, 0);
  SelectObject(a, full);
  SelectObject(b, half);
  PrintWindow(h, a, PW_CLIENTONLY | 2 /* PW_RENDERFULLCONTENT */);
  SetStretchBltMode(b, HALFTONE);
  BitBlt(b, 0, 0, W, H, a, X, 0, SRCCOPY);
  GdiFlush();
  const DWORD row = (W * 3 + 3) & ~3u, size = row * H;
  BITMAPFILEHEADER head{0x4D42, DWORD(54 + size), 0, 0, 54};
  char name[40];
  std::snprintf(name, sizeof name, "shot_%04d.bmp", n);
  if (std::FILE* f = _wfopen((g_dir / "shot.tmp").c_str(), L"wb")) {
    std::fwrite(&head, 1, 14, f);
    std::fwrite(&info.bmiHeader, 1, 40, f);
    std::fwrite(bits, 1, size, f);
    std::fclose(f);
    MoveFileExW((g_dir / "shot.tmp").c_str(), (g_dir / name).c_str(), MOVEFILE_REPLACE_EXISTING);
  }
  DeleteObject(half);
  DeleteObject(full);
  DeleteDC(a);
  DeleteDC(b);
  ReleaseDC(nullptr, screen);
}

void Worker() {
  int seconds = 0, n = 0;
  float loudest = 0;
  CoInitializeEx(nullptr, COINIT_MULTITHREADED);
  uint64_t before = 0;
  std::ofstream(g_dir / "fps.txt") << "seconds fps avg_ms p99_ms max_ms\n";
  for (;;) {
    std::this_thread::sleep_for(std::chrono::seconds(1));
    ++seconds;
    float now_peak = 0;
    NptSoundPeak(now_peak);
    loudest = std::max(loudest, now_peak);
    std::error_code ec;
    if (std::filesystem::exists(g_dir / "shot.txt", ec)) {
      std::filesystem::rename(g_dir / "shot.txt", g_dir / "shot.done", ec);
      Shot(9000 + n++ % 900);
    } else if (int every = REXCVAR_GET(npt_shot_every); every > 0 && seconds % every == 0) {
      for (int k = 0; k < std::max(1, int(REXCVAR_GET(npt_shot_burst))); ++k) Shot(n++ % 900);
    }
    if (seconds % 5) continue;
    std::vector<float> ms;
    {
      std::lock_guard lock(g_mutex);
      ms.swap(g_ms);
    }
    std::ofstream out(g_dir / "fps.txt", std::ios::app);
    if (ms.empty()) {
      out << seconds << " 0 0 0 0\n";
      continue;
    }
    float sum = 0;
    for (float m : ms) sum += m;
    std::sort(ms.begin(), ms.end());
    char line[96];
    std::snprintf(line, sizeof line, "%d %.1f %.2f %.2f %.1f peak %.3f\n", seconds, 1000.f * ms.size() / sum, sum / ms.size(),
                  ms[size_t(ms.size() * 0.99f) - (ms.size() > 1 ? 1 : 0)], ms.back(), loudest);
    loudest = 0;
    out << line;
    if (auto* mem = rex::system::kernel_memory()) {  // the weather in force
      auto f = [&](uint32_t at) { return rex::memory::load_and_swap<float>(mem->TranslateVirtual<const uint8_t*>(at)); };
      std::ofstream(g_dir / "wx.txt", std::ios::app) << seconds << " wet " << f(0x84F3F91Cu) << " temperature " << f(0x84F3F914u);
      auto u = [&](uint32_t at) { return rex::memory::load_and_swap<uint32_t>(mem->TranslateVirtual<const uint8_t*>(at)); };
      std::ofstream wx(g_dir / "wx.txt", std::ios::app);
      wx << " interval " << u(0x84EEC3ECu) << " replay " << std::hex << u(0x84F40700u) << std::dec << " asked";
      for (uint32_t i = 0; i < 7; ++i) wx << " " << u(0x84D21ED0u + i * 8) << "/" << u(0x84D21ED4u + i * 8);
      wx << "\n";
    }
    (void)before;
  }
}

}  // namespace
bool NptPlaycallSeen(int layout);  // npt_playcall.cpp
namespace {
class Pad final : public rex::input::InputDriver {
 public:
  explicit Pad(rex::ui::Window* w) : InputDriver(w, 0) {}
  X_STATUS Setup() override { return X_STATUS_SUCCESS; }
  void EnumerateDevices(std::vector<rex::input::DeviceInfo>& out) override {
    rex::input::DeviceInfo d{};
    d.id = kId;
    d.name = "NPT test pad";
    d.guid = "npt-test-pad";
    out.push_back(d);
  }
  X_RESULT GetDeviceState(rex::input::DeviceId id, rex::input::X_INPUT_STATE* s) override {
    if (id != kId) return X_ERROR_DEVICE_NOT_CONNECTED;
    Step();
    *s = {};
    s->packet_number = ++packet_;
    s->gamepad.buttons = buttons_;
    s->gamepad.left_trigger = uint8_t(lt_ * 255);
    s->gamepad.right_trigger = uint8_t(rt_ * 255);
    s->gamepad.thumb_lx = int16_t(axis_[0] * 32767);
    s->gamepad.thumb_ly = int16_t(axis_[1] * 32767);
    s->gamepad.thumb_rx = int16_t(axis_[2] * 32767);
    s->gamepad.thumb_ry = int16_t(axis_[3] * 32767);
    return X_ERROR_SUCCESS;
  }
  X_RESULT GetDeviceCapabilities(rex::input::DeviceId id, uint32_t, rex::input::X_INPUT_CAPABILITIES* c) override {
    if (id != kId) return X_ERROR_DEVICE_NOT_CONNECTED;
    *c = {};
    c->type = 1;
    c->sub_type = 1;
    c->gamepad.buttons = 0xFFFF;
    return X_ERROR_SUCCESS;
  }
  X_RESULT SetDeviceVibration(rex::input::DeviceId id, rex::input::X_INPUT_VIBRATION*) override {
    return id == kId ? X_ERROR_SUCCESS : X_ERROR_DEVICE_NOT_CONNECTED;
  }
  X_RESULT GetDeviceKeystroke(rex::input::DeviceId, uint32_t, rex::input::X_INPUT_KEYSTROKE*) override {
    return X_ERROR_EMPTY;
  }

 private:
  static constexpr rex::input::DeviceId kId = rex::input::DeviceId(0x4E505431);
  struct Cmd {
    std::string key;
    float value;
    int ms;
  };
  void Step() {
    const auto now = Clock::now();
    if (now < until_) return;
    buttons_ = 0;
    lt_ = rt_ = 0;
    std::fill(axis_, axis_ + 4, 0.f);
    if (gap_) {
      gap_ = false;
      until_ = now + std::chrono::milliseconds(120);
      return;
    }
    if (queue_.empty()) {
      if (now < poll_) return;
      poll_ = now + std::chrono::milliseconds(200);
      std::error_code ec;
      if (!std::filesystem::exists(g_dir / "pad.txt", ec)) return;
      std::filesystem::rename(g_dir / "pad.txt", g_dir / "pad.run", ec);
      std::ifstream in(g_dir / "pad.run");
      std::string line;
      while (std::getline(in, line)) {
        std::istringstream f(line);
        std::string k;
        float a = 100, b = -1;
        if (!(f >> k)) continue;
        f >> a >> b;
        const bool analog = k == "LX" || k == "LY" || k == "RX" || k == "RY" || k == "LT" || k == "RT";
        queue_.push_back(analog ? Cmd{k, a, int(b < 0 ? 200 : b)} : Cmd{k, 1, int(a)});
      }
      std::reverse(queue_.begin(), queue_.end());
      if (queue_.empty()) return;
    }
    if (queue_.back().key == "menu") {  // "menu 1": A (and the kick) until the play-call menu of a play from scrimmage is up in that layout
      static int turn = 0;
      if (NptPlaycallSeen(queue_.back().ms)) { queue_.pop_back(); turn = 0; until_ = now + std::chrono::milliseconds(700); return; }
      ++turn;
      if (turn % 3 == 1) buttons_ = 0x1000; else if (turn % 3 == 2) axis_[3] = -1.f; else axis_[3] = 1.f;
      gap_ = turn % 3 != 2;
      until_ = now + std::chrono::milliseconds(turn % 3 == 2 ? 700 : 150);
      return;
    }
    Cmd c = queue_.back();
    queue_.pop_back();
    static const std::map<std::string, uint16_t> kKeys = {
        {"UP", 1}, {"DOWN", 2}, {"LEFT", 4}, {"RIGHT", 8}, {"START", 16}, {"BACK", 32}, {"L3", 64}, {"R3", 128},
        {"LB", 256}, {"RB", 512}, {"A", 0x1000}, {"B", 0x2000}, {"X", 0x4000}, {"Y", 0x8000}};
    if (auto it = kKeys.find(c.key); it != kKeys.end()) buttons_ = it->second;
    if (c.key == "LX") axis_[0] = c.value;
    if (c.key == "LY") axis_[1] = c.value;
    if (c.key == "RX") axis_[2] = c.value;
    if (c.key == "RY") axis_[3] = c.value;
    if (c.key == "LT") lt_ = c.value;
    if (c.key == "RT") rt_ = c.value;
    if (c.key == "shot") Shot(c.ms);
    gap_ = c.key != "wait" && c.key != "shot";
    until_ = now + std::chrono::milliseconds(c.key == "shot" ? 1 : c.ms);
  }
  std::vector<Cmd> queue_;
  Clock::time_point until_{}, poll_{};
  bool gap_ = false;
  uint16_t buttons_ = 0;
  float lt_ = 0, rt_ = 0, axis_[4] = {};
  uint32_t packet_ = 0;
};
}  // namespace

void NptTestFrame() {
  if (g_dir.empty()) return;
  const auto now = Clock::now();
  if (g_last.time_since_epoch().count()) {
    std::lock_guard lock(g_mutex);
    g_ms.push_back(std::chrono::duration<float, std::milli>(now - g_last).count());
  }
  g_last = now;
}

void NptTestStart(rex::Runtime* runtime) {
  const std::string dir = REXCVAR_GET(npt_test_dir);
  if (dir.empty()) return;
  g_dir = std::filesystem::path(dir);
  std::error_code ec;
  std::filesystem::create_directories(g_dir, ec);
  if (auto* input = static_cast<rex::input::InputSystem*>(runtime->input_system()))
    input->AddDriver(std::make_unique<Pad>(nullptr));
  std::thread(Worker).detach();
  REXLOG_INFO("NPT: test helper on ({})", dir);
}

bool NptTestSilent() { return !std::string(REXCVAR_GET(npt_test_dir)).empty() && REXCVAR_GET(audio_mute); }

void NptSoundPeak(float& peak) {
  using Microsoft::WRL::ComPtr;
  ComPtr<IMMDeviceEnumerator> all;
  ComPtr<IMMDevice> out;
  ComPtr<IAudioSessionManager2> manager;
  ComPtr<IAudioSessionEnumerator> list;
  int count = 0;
  if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&all))) ||
      FAILED(all->GetDefaultAudioEndpoint(eRender, eConsole, &out)) ||
      FAILED(out->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr, reinterpret_cast<void**>(manager.GetAddressOf()))) ||
      FAILED(manager->GetSessionEnumerator(&list)) || FAILED(list->GetCount(&count)))
    return;
  for (int i = 0; i < count; ++i) {
    ComPtr<IAudioSessionControl> one;
    ComPtr<IAudioSessionControl2> two;
    ComPtr<IAudioMeterInformation> meter;
    DWORD pid = 0;
    float value = 0;
    if (SUCCEEDED(list->GetSession(i, &one)) && SUCCEEDED(one.As(&two)) && SUCCEEDED(two->GetProcessId(&pid)) &&
        pid == GetCurrentProcessId() && SUCCEEDED(one.As(&meter)) && SUCCEEDED(meter->GetPeakValue(&value)))
      peak = std::max(peak, value);
  }
}

// A line in <test dir>\notes.txt (nothing without a test dir).
void NptTestNote(const std::string& text) {
  if (!g_dir.empty()) std::ofstream(g_dir / "notes.txt", std::ios::app) << text << "\n";
}
