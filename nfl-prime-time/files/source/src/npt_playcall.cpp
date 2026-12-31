// The play-calling menu in his own design (Drew, 26 Dec 2026: "Let's add this for our play calling menu", with a picture).
// The game's menu keeps running underneath: every button, page and play stays the game's own, and its cards with the
// formation and the play art show through holes in our board.
//
// The game's menu: two sides, S = 0x85212D38 (scene S + 776 = 0x85213040) and 0x85213318 (scene 0x85213620). S: +0 state (11 =
// closed), +8 side, +12 way of choosing (0 formation), +28 the book, +44 page (byte), +45 pages - 1, +46 / +47 the same across,
// +64 flipped, +76 set, +80 formation once chosen, +172 plays shown, +176 + 16 n -> play or formation (name at +0). The layout
// of the scene, 0x85213BC8 / 0x85213BC4: 1 formation, 2-5 others, 3 the three plays. 84A26B00(S, groups[25], counts[25], what,
// *, *) lists the groups of formations. The scene is drawn by 8472AD90 (r24 = scene): per part its place is worked out at
// 8472AE90 (state r1 + 96: x, y, z at +0x30, alpha +0x64), a callback writes its text (r1 + 272) and 846933C0 draws it.
// The camera of the 2D scenes: the current one is 688 bytes at 0x84EE7C50; 84B13458(camera) sets one.
#include <algorithm>
#include <cctype>
#include <memory>
#include <utility>
#include <atomic>
#include <chrono>
#include <cstring>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <mutex>
#include <set>
#include <string>
#include <vector>
#include <imgui.h>
#include <rex/cvar.h>
#include <rex/memory/utils.h>
#include <rex/ppc.h>
#include <rex/system/function_dispatcher.h>
#include <rex/system/kernel_state.h>
#include <rex/system/thread_state.h>
#include <rex/ui/imgui_dialog.h>
#include <rex/ui/imgui_drawer.h>
#include "guest_probe.h"
#include "plain_letter.h"
REXCVAR_DECLARE(std::string, npt_test_dir);
REXCVAR_DEFINE_BOOL(npt_playcall, true, "NPT", "The play-calling menu in the Prime Time design");
ImFont* NptFontHead();  // npt_menu.cpp
ImFont* NptFontText();
void NptTestNote(const std::string& text);

static std::atomic<int64_t> g_seen_ms[4]{};  // by layout: last seen open
static int64_t NowMs() { return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
bool NptPlaycallSeen(int layout) { if (layout == 0) return NptPlaycallSeen(1) || NptPlaycallSeen(2); return layout > 0 && layout < 4 && NowMs() - g_seen_ms[layout] < 150; }
namespace {
auto* Mem() { return rex::system::kernel_memory(); }
bool Ok(uint32_t p, uint32_t n = 4) { return p >= 0x10000u && p < 0xF0000000u && GuestReadable(p, n); }
uint8_t* B(uint32_t p) { return Mem()->TranslateVirtual<uint8_t*>(p); }
uint32_t U(uint32_t p) { return Ok(p) ? rex::memory::load_and_swap<uint32_t>(B(p)) : 0; }
float F(uint32_t p) { return Ok(p) ? rex::memory::load_and_swap<float>(B(p)) : 0.f; }
std::string Wide(uint32_t p) {
  std::string s;
  for (int i = 0; i < 90 && Ok(p + i * 2, 2); ++i) { const uint16_t c = rex::memory::load_and_swap<uint16_t>(B(p + i * 2)); if (!c) break; s += c < 128 && c >= 32 ? char(c) : '?'; }
  return s;
}
int Side(uint32_t scene) { return scene == 0x85213040 ? 0 : scene == 0x85213620 ? 1 : -1; }
uint32_t g_saved = 0, g_moved = 0;
bool g_shifted = false;
void Camera(uint32_t at) {
  uint64_t args[1] = {at};
  rex::system::kernel_state()->function_dispatcher()->ExecuteTrap(rex::runtime::ThreadState::Get(), 0x84B13458, args, 1);
}

constexpr float kShiftX = 127.f, kShiftY = 305.3f;
struct Shown {
  int64_t ms = 0; int side = 0, way = 0, page = 0, pages = 0, across = 0, acrosses = 0, cards = 0, group = 0; bool field = true, flipped = false, coach = false, flip = false, other = false;
  std::string title, names[3], big[3], tail[3], sub1, sub2, people; std::vector<std::string> groups;
};
std::mutex g_mutex; Shown g_shown;
struct Work { std::string grid[21], form[12]; } g_work, g_last;  // the scene's texts, this drawing and the one before (guest thread)
std::string Trim(std::string t) { while (!t.empty() && t.back() == ' ') t.pop_back(); while (!t.empty() && t.front() == ' ') t.erase(t.begin()); return t; }
// What the menu shows now; false when it is closed or shows something we don't draw.
bool Capture(uint32_t scene, int side) {
  g_last = std::exchange(g_work, Work{});
  if (!REXCVAR_GET(npt_playcall) || !NptFontHead()) return false;
  const uint32_t s = scene - 776, state = U(s), layout = U(side ? 0x85213BC4 : 0x85213BC8), count = U(s + 172);
  if (state == 0 || state >= 9 || layout < 1 || layout > 5 || count < 1 || count > 3) return false;
  static std::vector<std::string> groups[2]; static int group[2] = {}, tick = 0; static uint32_t book[2] = {};
  Shown n; n.side = side; n.way = int(U(s + 12)); n.page = B(s + 44)[0]; n.pages = B(s + 45)[0]; n.across = B(s + 46)[0]; n.acrosses = B(s + 47)[0]; n.flipped = U(s + 64) != 0;
  n.cards = layout == 2 || (layout == 1 && count == 1 && n.way == 1) ? 1 : 3; n.field = layout < 4;
  if (n.cards == 1) {
    if (++tick % 20 == 1 || U(s + 28) != book[side] || groups[side].empty()) {  // the groups of formations, asked now and then
      static uint32_t out = Mem()->SystemHeapAlloc(256, 0x10);
      if (out) {  // ask even once a formation is chosen (+80), so the list is there on the first preview too; keep the old list if this comes back empty
        std::memset(B(out), 0, 256);
        uint64_t a[6] = {s, out, out + 128, 0, out + 176, out + 180};
        const int k = int(rex::system::kernel_state()->function_dispatcher()->ExecuteTrap(rex::runtime::ThreadState::Get(), 0x84A26B00, a, 6));
        if (k > 0) {
          groups[side].clear();
          for (int i = 0; i < std::min(k, 25); ++i) groups[side].push_back(Wide(U(U(out + 4 * i))));
          book[side] = U(s + 28);
        }
      }
    }
    group[side] = n.page;
    const auto& f = g_last.form;
    n.names[0] = Wide(U(U(s + 176))); n.coach = !f[6].empty(); n.sub1 = f[7]; n.sub2 = f[9]; n.flip = f[2] == "FLIP"; n.other = !f[11].empty();
  } else {
    const auto& g = g_last.grid;
    n.title = g[1]; n.flip = g[2] == "FLIP";
    for (uint32_t i = 0; i < count; ++i) {
      n.names[i] = Trim(g[6 + i]);
      if (n.names[i].empty() && n.field) n.names[i] = Wide(U(U(s + 176 + 16 * i)));
      if (layout == 5) { const std::string t = Trim(g[18 + i]); const size_t k = t.find(' '); n.big[i] = t.substr(0, k); n.tail[i] = k == std::string::npos ? "PLAYS" : t.substr(k + 1); }
      if (layout == 4) { n.big[i] = Trim(g[11 + 3 * i]); n.tail[i] = Trim(g[9 + 3 * i]) + " PLAYS"; }
    }
    n.other = n.way != 1 && state < 5;
    n.coach = layout == 3;  // the plays screen: LT asks the coach for his pick
  }
  n.groups = groups[side]; n.group = group[side]; n.ms = NowMs();
  std::lock_guard lock(g_mutex);
  g_shown = std::move(n);
  return g_shown.field;
}
}  // namespace

// 0x8472ADA8-ish: the scene starts / ends (the calls are made from scorebug_overlay.cpp's hook and the function's last lines)
void NptPlaycallSceneStart(uint32_t scene) {
  const int side = Side(scene);
  if (side < 0) return;
  const bool test = !std::string(REXCVAR_GET(npt_test_dir)).empty();
  if (test) {
    const std::string first = Wide(U(U(scene - 776 + 176)));
    if (!first.empty() && first.find("ick") == std::string::npos) { const uint32_t l = U(side ? 0x85213BC4 : 0x85213BC8), st = U(scene - 776); if (l < 4 && st < 9) g_seen_ms[l] = NowMs(); }
    static std::set<uint64_t> seen; static int dumps = 0;
    const uint32_t s = scene - 776, layout = U(side ? 0x85213BC4 : 0x85213BC8);
    const uint64_t key = uint64_t(U(s)) << 32 | layout << 16 | side << 8 | B(s + 44)[0] << 1 | (U(s + 80) ? 1 : 0);
    if (seen.insert(key).second && dumps < 40) {
      ++dumps;
      char b[400]; std::snprintf(b, sizeof b, "playcall side %d state %u layout %u way %u page %u/%u across %u/%u flip %u count %u groups:", side, U(s), layout, U(s + 12), B(s + 44)[0], B(s + 45)[0], B(s + 46)[0], B(s + 47)[0], U(s + 64), U(s + 172));
      std::string o = b;
      for (uint32_t i = 0; i < std::min(3u, U(s + 172)); ++i) o += " [" + Wide(U(U(s + 176 + 16 * i))) + "]";
      o += " s80=" + std::to_string(U(s + 80));
      if (layout == 1 || layout == 2) {
        static uint32_t out = Mem()->SystemHeapAlloc(256, 0x10);
        std::memset(B(out), 0, 256);
        uint64_t a[6] = {s, out, out + 128, 0, out + 176, out + 180};
        const int n = int(rex::system::kernel_state()->function_dispatcher()->ExecuteTrap(rex::runtime::ThreadState::Get(), 0x84A26B00, a, 6));
        o += " | " + std::to_string(n) + ":";
        for (int i = 0; i < std::min(n, 25); ++i) o += " " + Wide(U(U(out + 4 * i))) + ",";
      }
      NptTestNote(o);
      if (dumps == 1) if (std::FILE* f = std::fopen((std::string(REXCVAR_GET(npt_test_dir)) + "/playcall.bin").c_str(), "wb")) { std::fwrite(B(0x85212D30), 1, 0x1000, f); std::fwrite(B(0x84EE7C40), 1, 0x400, f); std::fwrite(B(0x84F40420), 1, 0x400, f); std::fclose(f); }
    }
  }
  if (!Capture(scene, side) || g_shifted) return;
  if (!g_saved) { g_saved = Mem()->SystemHeapAlloc(1600, 0x10); g_moved = g_saved + 800; }
  if (!g_saved) return;
  std::memcpy(B(g_saved), B(0x84EE7C50), 688);
  std::memcpy(B(g_moved), B(0x84EE7C50), 688);
  // The game's fields and play art go through this camera's place on the picture; the defense's panel is at the top (+190 units).
  rex::memory::store_and_swap<uint32_t>(B(g_moved + 500), U(g_moved + 500) + uint32_t(std::lround(kShiftX * float(U(g_moved + 508)) / 1280.f)));
  if (side) rex::memory::store_and_swap<uint32_t>(B(g_moved + 504), U(g_moved + 504) + uint32_t(std::lround(kShiftY * float(U(g_moved + 512)) / 720.f)));
  Camera(g_moved);
  g_shifted = true;
}
void NptPlaycall_8472AF50(PPCRegister& r24) {
  if (!g_shifted || Side(r24.u32) < 0) return;
  g_shifted = false;
  Camera(g_saved);
}
// 0x8472AEE0: one part of an object (r30, parts at [+80], 0x90 bytes each, [+76] of them) is done; its text is at r1 + 272.
void NptPlaycall_8472AEE0(PPCRegister& r1, PPCRegister& r24, PPCRegister& r30, PPCRegister& r31) {
  const int side = Side(r24.u32);
  if (side < 0) return;
  const uint32_t parts = U(r30.u32 + 76), index = (r31.u32 - U(r30.u32 + 80)) / 0x90;
  if (parts >= 21 && index < 21) g_work.grid[index] = Wide(r1.u32 + 272);
  else if (parts == 12 && index < 12) g_work.form[index] = Wide(r1.u32 + 272);
}

namespace {
// ---- his design, 1280 x 720 (his picture is 1672 wide)
constexpr ImU32 Gold(int a) { return IM_COL32(244, 196, 62, a); }
class Board : public rex::ui::ImGuiDialog {
 public:
  explicit Board(rex::ui::ImGuiDrawer* drawer) : ImGuiDialog(drawer) {}
 protected:
  void OnDraw(ImGuiIO& io) override {
    const float dt = std::min(.1f, io.DeltaTime);
    Shown now;
    { std::lock_guard lock(g_mutex); now = g_shown; }
    const bool up = REXCVAR_GET(npt_playcall) && NptFontHead() && NowMs() - now.ms < 120;
    if (up) {
      if (now.page != shown_.page || now.across != shown_.across || now.cards != shown_.cards || now.way != shown_.way) turn_ = 0.f;
      shown_ = std::move(now);
    }
    alpha_ = std::clamp(alpha_ + (up ? dt / .12f : -dt / .10f), 0.f, 1.f);
    turn_ = std::min(1.f, turn_ + dt / .18f);
    if (alpha_ <= 0.f) return;
    Draw(io);
  }
 private:
  void Draw(ImGuiIO& io) {
    const float s = std::min(io.DisplaySize.x / 1280.f, io.DisplaySize.y / 720.f);
    const ImVec2 at((io.DisplaySize.x - 1280.f * s) * .5f, (io.DisplaySize.y - 720.f * s) * .5f);
    const float drop = (1.f - alpha_) * (1.f - alpha_) * 26.f;
    auto P = [&](float x, float y) { return ImVec2(at.x + x * s, at.y + (y + drop) * s); };
    const int a = int(std::lround(alpha_ * 255.f));
    ImDrawList* d = ImGui::GetForegroundDrawList();
    d->PushClipRect(at, ImVec2(at.x + 1280.f * s, at.y + 720.f * s), true);
    // His board fills the whole screen: cover the game's field, players and crowd that show above the head, but leave the ESPN scorebug (top right) showing so the score, clock and down stay up while picking a play. The head and tabs are drawn on top below.
    const ImU32 topc = IM_COL32(13, 15, 21, a * 250 / 255), midc = IM_COL32(20, 23, 30, a * 250 / 255), botc = IM_COL32(25, 29, 38, a * 250 / 255);
    d->AddRectFilledMultiColor(P(0, 0), P(966, 335), topc, topc, botc, botc);      // left of the scorebug, to the head
    d->AddRectFilledMultiColor(P(966, 184), P(1280, 335), midc, midc, botc, botc);  // under the scorebug
    ImFont *head = NptFontHead(), *text = NptFontText();
    auto width = [&](ImFont* f, float size, const std::string& t) { return f->CalcTextSizeA(size * s, FLT_MAX, 0, t.c_str()).x / s; };
    auto put = [&](ImFont* f, float size, float x, float y, ImU32 c, const std::string& t) { d->AddText(f, size * s, P(x, y), c, t.c_str()); };
    auto fit = [&](ImFont* f, float size, float x, float y, float room, ImU32 c, const std::string& t) { const float w = width(f, size, t); const float k = w > room ? room / w : 1.f; put(f, size * k, x, y + size * (1 - k) * .5f, c, t); };
    auto upper = [](std::string t) { for (char& c : t) c = char(toupper(c)); return t; };
    const bool grid = shown_.cards == 3, field = shown_.field;
    // The holes the game's own cards show through.
    struct Hole { float x0, x1; };
    static constexpr Hole kThree[3] = {{282.5f, 594.5f}, {612.5f, 923.5f}, {939.f, 1251.5f}};
    const float y0 = 430.f, y1 = 601.f;
    const Hole one{282.5f, 1251.5f};
    // ---- the board
    auto shade = [&](float y) { const float k = std::clamp((y - 280.f) / 440.f, 0.f, 1.f); return IM_COL32(int(24 - 13 * k), int(28 - 15 * k), int(37 - 18 * k), a * 250 / 255); };
    auto plate = [&](float x0, float ya, float x1, float yb) { d->AddRectFilledMultiColor(P(x0, ya), P(x1, yb), shade(ya), shade(ya), shade(yb), shade(yb)); };
    { // the slanted head of the board
      const ImVec2 q[5] = {P(28, 334), P(56, 279), P(790, 280), P(1280, 318), P(1280, 334)};
      d->AddConvexPolyFilled(q, 5, IM_COL32(27, 31, 41, a * 250 / 255));
      const ImVec2 l[3] = {P(56, 279), P(790, 280), P(1280, 318)};
      d->AddPolyline(l, 3, IM_COL32(150, 160, 176, a * 150 / 255), 0, 1.4f * s);
      const ImVec2 g[4] = {P(34, 279), P(55, 279), P(28, 333), P(7, 333)};
      d->AddConvexPolyFilled(g, 4, Gold(a));
      put(head, 34, 66, 279, IM_COL32(236, 240, 248, a), "PRIME TIME");
      float x = 92; for (const char* c = "FOOTBALL"; *c; ++c) { put(head, 15, x, 311, Gold(a), std::string(1, *c)); x += 15.5f; }
      d->AddLine(P(232, 290), P(232, 324), IM_COL32(200, 206, 216, a * 190 / 255), 1.5f * s);
      put(text, 34, 252, 287, IM_COL32(238, 242, 250, a), "PLAY CALLING");
    }
    plate(0, 334, 1280, field ? y0 : 720);
    if (field) {
      float x = 0;
      if (grid) for (const Hole& h : kThree) { plate(x, y0, h.x0, y1); x = h.x1; } else { plate(0, y0, one.x0, y1); x = one.x1; }
      plate(x, y0, 1280, y1);
      plate(0, y1, 1280, 720);
    }
    d->AddLine(P(0, 334), P(1280, 334), IM_COL32(130, 140, 156, a * 130 / 255), 1.f * s);
    d->AddLine(P(22, 371), P(1262, 371), IM_COL32(130, 140, 156, a * 130 / 255), 1.f * s);
    // ---- the ways of choosing
    struct Tab { const char* name; int way; };
    static constexpr Tab kTabs[5] = {{"COACH SUGGESTIONS", 2}, {"FORMATION", 1}, {"CONCEPT", 3}, {"PERSONNEL", 0}, {"PLAYER", 4}};
    float x = 72;
    for (int i = 0; i < 5; ++i) {
      const float w = width(text, 23, kTabs[i].name);
      if (kTabs[i].way == shown_.way) {
        const ImVec2 q[4] = {P(x - 24, 340), P(x + w + 28, 340), P(x + w + 18, 366), P(x - 34, 366)};
        d->AddConvexPolyFilled(q, 4, Gold(a));
        put(head, 23, x, 341, IM_COL32(16, 18, 24, a), kTabs[i].name);
      } else put(text, 23, x, 341, IM_COL32(222, 227, 236, a), kTabs[i].name);
      x += w + 58;
      if (i < 4) d->AddLine(P(x - 29, 345), P(x - 29, 361), IM_COL32(180, 188, 200, a * 170 / 255), 1.2f * s);
    }
    auto round = [&](float cx, float cy, const char* k, ImU32 c, float r = 12.5f) {
      d->AddCircleFilled(P(cx, cy), r * s, IM_COL32(10, 12, 18, a), 28); d->AddCircle(P(cx, cy), r * s, c, 28, 2.f * s);
      const ImVec2 z = text->CalcTextSizeA(20.f * s, FLT_MAX, 0, k); d->AddText(text, 20.f * s, ImVec2(P(cx, cy).x - z.x * .5f, P(cx, cy).y - z.y * .5f), c, k);
    };
    const ImU32 kX = IM_COL32(64, 146, 255, a), kA = IM_COL32(104, 214, 62, a), kB = IM_COL32(240, 66, 58, a), kY = IM_COL32(250, 204, 44, a);
    // ---- the list on the left
    const float lx0 = 26, lx1 = 254;
    d->AddRect(P(lx0, 386), P(lx1, 601), IM_COL32(96, 106, 122, a * 120 / 255), 0, 0, 1.f * s);
    if (!shown_.groups.empty() && shown_.way == 1) {
      const int n = int(shown_.groups.size()), room = 5, lit = std::clamp(shown_.group, 0, n - 1), from = std::clamp(lit - 2, 0, std::max(0, n - room));
      for (int i = 0; i < std::min(n, room); ++i) {
        const int k = from + i; const float y = 386.f + 43.f * i;
        if (k == lit) {
          const ImVec2 q[5] = {P(lx0, y), P(lx1 - 12, y), P(lx1, y + 21.5f), P(lx1 - 12, y + 43), P(lx0, y + 43)};
          d->AddConvexPolyFilled(q, 5, Gold(a));
          const ImVec2 t[3] = {P(lx1 - 26, y + 14), P(lx1 - 17, y + 21.5f), P(lx1 - 26, y + 29)}; d->AddTriangleFilled(t[0], t[1], t[2], IM_COL32(16, 18, 24, a));
          fit(head, 27, lx0 + 20, y + 8, 180, IM_COL32(16, 18, 24, a), upper(shown_.groups[k]));
        } else {
          fit(text, 26, lx0 + 20, y + 8, 196, IM_COL32(226, 231, 240, a), upper(shown_.groups[k]));
          if (k + 1 != lit) d->AddLine(P(lx0 + 1, y + 43), P(lx1 - 1, y + 43), IM_COL32(96, 106, 122, a * 120 / 255), 1.f * s);
        }
      }
    } else {
      std::string title = shown_.way == 3 ? "PLAY TYPE" : shown_.way == 0 ? "PACKAGE" : shown_.way == 4 ? "PLAYER" : shown_.way == 2 ? "COACH'S PICK" : "FORMATION";
      if (shown_.way == 1) { const std::string nm = !shown_.title.empty() ? shown_.title : shown_.names[0]; if (!nm.empty()) title = upper(nm); }  // a formation screen with no group list: name it, never "SPECIAL TEAMS"
      const ImVec2 q[5] = {P(lx0, 386), P(lx1 - 12, 386), P(lx1, 407.5f), P(lx1 - 12, 429), P(lx0, 429)};
      d->AddConvexPolyFilled(q, 5, Gold(a)); fit(head, 27, lx0 + 20, 394, 196, IM_COL32(16, 18, 24, a), title);
      for (int i = 0; i < 3 && grid; ++i) { fit(text, 25, lx0 + 20, 438 + 43 * i, 196, IM_COL32(226, 231, 240, a), upper(shown_.names[i])); d->AddLine(P(lx0 + 1, 472 + 43 * i), P(lx1 - 1, 472 + 43 * i), IM_COL32(96, 106, 122, a * 120 / 255), 1.f * s); }
    }
    // ---- the cards
    auto card = [&](float x0, float x1, const char* key, ImU32 kc, const std::string& name, bool lit) {
      const ImU32 edge = lit ? Gold(a) : IM_COL32(118, 128, 144, a * 190 / 255);
      d->AddRectFilledMultiColor(P(x0, 386), P(x1, y0), IM_COL32(34, 39, 51, a), IM_COL32(34, 39, 51, a), IM_COL32(17, 20, 28, a), IM_COL32(17, 20, 28, a));
      d->AddLine(P(x0, y0), P(x1, y0), edge, 1.f * s);
      round(x0 + 24, 408, key, kc);
      const float slide = (1.f - turn_) * (1.f - turn_) * 12.f;
      fit(head, 28, x0 + 50 + slide, 392, x1 - x0 - 60, IM_COL32(242, 245, 252, int(a * (.35f + .65f * turn_))), upper(name));
      d->AddRect(P(x0 - 1, 385), P(x1 + 1, y1 + 1), edge, 0, 0, (lit ? 3.f : 1.2f) * s);
    };
    if (grid) {
      const char* keys[3] = {"X", "A", "B"}; const ImU32 colors[3] = {kX, kA, kB};
      for (int i = 0; i < 3; ++i) {
        if (shown_.names[i].empty()) { if (field) d->AddRectFilled(P(kThree[i].x0, y0), P(kThree[i].x1, y1), shade(500)); continue; }
        if (!field) Picture(d, P, s, a, kThree[i].x0, kThree[i].x1, y0, y1, i);
        card(kThree[i].x0, kThree[i].x1, keys[i], colors[i], shown_.names[i], i == 1);
      }
    } else {
      card(one.x0, one.x1, "A", kA, shown_.names[0], true);
      if (shown_.acrosses > 0) {
        const std::string t = std::to_string(shown_.across + 1) + " / " + std::to_string(shown_.acrosses + 1); const float w = width(text, 22, t);
        put(text, 22, 1214 - w, 396, IM_COL32(222, 227, 236, a), t);
        d->AddTriangleFilled(P(1204 - w, 401), P(1204 - w, 415), P(1195 - w, 408), Gold(a)); d->AddTriangleFilled(P(1225, 401), P(1234, 408), P(1225, 415), Gold(a));
      }
    }
    // ---- the line under the cards
    {
      const ImVec2 q[4] = {P(272, 648), P(286, 612), P(1256, 612), P(1240, 648)};
      d->AddConvexPolyFilled(q, 4, IM_COL32(26, 30, 40, a)); d->AddPolyline(q, 4, IM_COL32(118, 128, 144, a * 170 / 255), ImDrawFlags_Closed, 1.f * s);
      const ImVec2 g[4] = {P(284, 614), P(296, 614), P(283, 646), P(271, 646)}; d->AddConvexPolyFilled(g, 4, Gold(a));
      std::vector<std::string> line{upper(shown_.title.empty() ? shown_.names[0] : shown_.title)};
      if (grid && field && shown_.pages > 0) line.push_back("PLAYS " + std::to_string(shown_.page * 3 + 1) + "-" + std::to_string(shown_.page * 3 + 3));
      if (!shown_.people.empty()) line.push_back(shown_.people);
      if (shown_.pages > 0) line.push_back((grid ? "PAGE " : "GROUP ") + std::to_string(shown_.page + 1) + " OF " + std::to_string(shown_.pages + 1));
      if (shown_.flipped) line.push_back("FLIPPED");
      float lx = 312;
      for (size_t i = 0; i < line.size(); ++i) {
        if (i) { d->AddLine(P(lx, 621), P(lx, 639), IM_COL32(180, 188, 200, a * 170 / 255), 1.2f * s); lx += 34; }
        put(i ? text : head, 24, lx, 617, IM_COL32(236, 240, 248, a), line[i]); lx += width(i ? text : head, 24, line[i]) + 34;
      }
      if (shown_.pages > 0) { d->AddTriangleFilled(P(1206, 627), P(1222, 627), P(1214, 618), Gold(a)); d->AddTriangleFilled(P(1206, 632), P(1222, 632), P(1214, 641), Gold(a)); }
    }
    // ---- the buttons
    d->AddLine(P(0, 662), P(1280, 662), IM_COL32(130, 140, 156, a * 110 / 255), 1.f * s);
    float bx = 30; bool first = true;
    auto next = [&] { if (!first) { d->AddLine(P(bx, 676), P(bx, 700), IM_COL32(130, 140, 156, a * 150 / 255), 1.f * s); bx += 24; } first = false; };
    auto label = [&](const std::string& t) { put(text, 23, bx, 676, IM_COL32(226, 231, 240, a), t); bx += width(text, 23, t) + 24; };
    auto key = [&](const char* k) { const float w = 34; d->AddRect(P(bx, 677), P(bx + w, 700), IM_COL32(214, 220, 230, a), 6.f * s, 0, 1.8f * s); const float tw = width(text, 19, k); put(text, 19, bx + (w - tw) * .5f, 678, IM_COL32(236, 240, 248, a), k); bx += w + 8; };
    if (shown_.pages > 0) { next(); d->AddTriangleFilled(P(bx, 687), P(bx + 14, 687), P(bx + 7, 678), IM_COL32(214, 220, 230, a)); d->AddTriangleFilled(P(bx, 691), P(bx + 14, 691), P(bx + 7, 700), IM_COL32(214, 220, 230, a)); bx += 24; label(!grid ? "FORMATION" : field && shown_.way != 0 ? "MORE PLAYS" : "MORE"); }
    if (!grid && shown_.acrosses > 0) { next(); d->AddTriangleFilled(P(bx, 689), P(bx + 9, 681), P(bx + 9, 697), IM_COL32(214, 220, 230, a)); d->AddTriangleFilled(P(bx + 13, 681), P(bx + 22, 689), P(bx + 13, 697), IM_COL32(214, 220, 230, a)); bx += 32; label("VARIATION"); }
    auto circle = [&](const char* k, ImU32 c, const std::string& t) { next(); round(bx + 12, 688, k, c); bx += 33; label(t); };
    if (!shown_.sub1.empty()) circle("X", kX, upper(shown_.sub1));
    if (!shown_.sub2.empty()) circle("B", kB, upper(shown_.sub2));
    if (shown_.coach) { next(); key("LT"); label("COACH'S PICK"); }
    if (shown_.flip) { next(); key("RB"); label("FLIP"); }
    if (shown_.other) circle("Y", kY, "OTHER WAYS"); else if (grid) circle("Y", kY, "BACK");
    d->PopClipRect();
  }
  // Play types and players have no field: a plain board of our own with the numbers the game gives.
  template <class F> void Picture(ImDrawList* d, F P, float s, int a, float x0, float x1, float y0, float y1, int i) {
    const bool pass = shown_.names[i].find("ass") != std::string::npos || shown_.names[i].find("creen") != std::string::npos;
    const ImU32 top = shown_.way == 3 ? (pass ? IM_COL32(24, 74, 140, a) : IM_COL32(140, 34, 40, a)) : IM_COL32(30, 44, 74, a), low = IM_COL32(12, 15, 22, a);
    d->AddRectFilledMultiColor(P(x0, y0), P(x1, y1), top, top, low, low);
    ImFont *head = NptFontHead(), *text = NptFontText();
    auto mid = [&](ImFont* f, float size, float y, ImU32 c, const std::string& t) { const float w = f->CalcTextSizeA(size * s, FLT_MAX, 0, t.c_str()).x / s; d->AddText(f, size * s, P((x0 + x1 - w) * .5f, y), c, t.c_str()); };
    mid(head, 74, y0 + 24, IM_COL32(244, 247, 252, a), shown_.big[i]);
    mid(text, 26, y0 + 98, Gold(a), shown_.tail[i]);
  }
  Shown shown_;
  float alpha_ = 0.f, turn_ = 1.f;
};
std::unique_ptr<Board> g_board;
}  // namespace
bool NptPlayBoardUp() { std::lock_guard lock(g_mutex); return REXCVAR_GET(npt_playcall) && NowMs() - g_shown.ms < 250; }  // scorebug_overlay.cpp: the small score at the top meanwhile
void NptPlayBoardCreate(rex::ui::ImGuiDrawer* drawer) { if (drawer && !g_board) g_board = std::make_unique<Board>(drawer); }
