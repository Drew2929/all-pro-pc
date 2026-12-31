// NFL Prime Time: the main menu in his own design (his art, slanted type, blue highlight), drawn over the game's.
// The game's menu keeps running underneath: the rows, the lit row and every button stay the game's own.
// The slide-in list menus ("2K Nav": Main Menu, Season, Rosters, Options, Features and their levels; handler 846F2E00):
//   open word 0x84D30474 (846F5518 opens, 846F5798 closes), level count 0x8500E390 (846F4270), the lit row of each level a
//   byte at 0x8500D908 + level - 1 (846F3E68 up, 846F3F48 down). The Nav itself is at 0x8500F890: depth +232, the open
//   pages at +8 + 4*depth (a page = its definition + 8). A page: title +0, rows +28, row count +60, 0x60 bytes a row:
//   name +4, or the page it opens +8; +0x5C bit 31 = not shown (846F0708).
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include <imgui.h>
#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/logging/macros.h>
#include <rex/memory/utils.h>
#include <rex/ppc.h>
#include <rex/system/function_dispatcher.h>
#include <rex/system/kernel_state.h>
#include <rex/system/thread_state.h>
#include <rex/ui/image_decode.h>
#include <rex/ui/imgui_dialog.h>
#include <rex/ui/imgui_drawer.h>
#include <rex/ui/immediate_drawer.h>
#include "guest_probe.h"
#include "plain_letter.h"

REXCVAR_DECLARE(std::string, npt_test_dir);
REXCVAR_DEFINE_BOOL(npt_menu, true, "NPT", "The main menu in the Prime Time design");
int64_t NptTitleFrameMs();  // boot_speed.cpp: last frame the title page updated
int64_t NptPressStartMs();  // boot_speed.cpp: last time the stock Press START was positioned
bool NptTitlePromptOn();     // boot_speed.cpp: apf_title_prompt

namespace {
constexpr uint32_t kMainMenu = 0x820F4348, kNav = 0x8500F890;
ImFont* g_head = nullptr;  // bold slanted
ImFont* g_text = nullptr;

auto* Mem() { return rex::system::kernel_memory(); }
bool Ok(uint32_t p, uint32_t n = 4) { return p >= 0x10000u && p < 0xF0000000u && GuestReadable(p, n); }
uint32_t U(uint32_t p) { return Ok(p) ? rex::memory::load_and_swap<uint32_t>(Mem()->TranslateVirtual<const uint8_t*>(p)) : 0; }
std::string Wide(uint32_t p) {
  std::string s;
  for (int i = 0; i < 60 && Ok(p + i * 2, 2); ++i) {
    const uint16_t c = rex::memory::load_and_swap<uint16_t>(Mem()->TranslateVirtual<const uint8_t*>(p + i * 2));
    if (!c) break;
    s += PlainLetter(c);
  }
  return s;
}
// A row has its own name, or opens a page and shows that page's title.
std::string RowName(uint32_t row) {
  std::string s = Wide(U(row + 4));
  if (s.empty()) s = Wide(U(U(row + 8)));
  return s;
}
constexpr uint32_t kOpenWord = 0x84D30474, kLevels = 0x8500E390, kLit = 0x8500D908, kGame = 0x851A2780, kTeamSelect = 0x820F6D38;
struct Item { std::string name; bool grey = false; };
struct List { uint32_t page = 0; int level = 0, lit = 0; std::string title; std::vector<Item> items; };
uint8_t Byte(uint32_t p) { return Ok(p, 1) ? *Mem()->TranslateVirtual<const uint8_t*>(p) : 0; }
bool OnField() {  // as menu_speed.cpp
  const uint32_t state = U(kGame + 0x38);
  return Ok(U(kGame)) && Ok(U(kGame + 0x6C)) && state >= 11 && state <= 18;
}
uint32_t TopPage(int* at = nullptr) {
  const int depth = int32_t(U(kNav + 232));
  if (depth < 0 || depth > 16) return 0;
  if (at) *at = depth;
  return U(kNav + 8 + depth * 4);
}
bool Read(uint32_t page, List& l) {
  if (!Ok(page, 0x48)) return false;
  const uint32_t rows = U(page + 28), n = U(page + 60);
  if (!Ok(rows, 0x60) || !n || n > 400) return false;
  l.page = page;
  l.level = int(U(kLevels));
  if (l.level < 1 || l.level > 200) return false;
  const int raw = Byte(kLit + l.level - 1);
  l.items.clear();
  l.lit = 0;
  for (uint32_t i = 0; i < n; ++i) {
    const uint32_t row = rows + i * 0x60, flags = U(row + 0x5C);
    if (flags & 0x80000000u) continue;
    if (int(i) == raw) l.lit = int(l.items.size());
    l.items.push_back({RowName(row), (flags & 0x40000000u) != 0});
  }
  for (Item& i : l.items) if (i.name.size() > 4 && i.name.ends_with(" : ?")) i.name.resize(i.name.size() - 4);  // "Challenge : <a sign of the game's own font>"
  l.title = Wide(U(page));
  return !l.items.empty();
}

// The pause menu on the field: the page whose list is drawn by us now, and when that was last so (the game's own drawing of
// that list is left out meanwhile, NptNavPiece_846EF6F4).
std::atomic<uint32_t> g_field_page{0};
std::atomic<int64_t> g_field_ms{0};
int64_t NowMs() { return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

struct Picture {
  std::filesystem::path path;
  std::unique_ptr<rex::ui::ImmediateTexture> texture;
  bool failed = false;
};

class Menu : public rex::ui::ImGuiDialog {
 public:
  Menu(rex::ui::ImGuiDrawer* drawer, std::function<rex::ui::ImmediateDrawer*()> immediate) : ImGuiDialog(drawer), immediate_(std::move(immediate)) {
    art_.path = rex::filesystem::GetExecutableFolder() / "data" / "menu" / "main.png";
  }

 protected:
  void OnDraw(ImGuiIO& io) override {
    DrawTitlePrompt(io);  // the title screen's own PRESS (A) TO START, drawn independently of the main menu
    const auto now = std::chrono::steady_clock::now();
    const float dt = std::min(0.1f, std::chrono::duration<float>(now - last_).count());
    last_ = now;
    bool up = false;
    const bool field = OnField();
    if (REXCVAR_GET(npt_menu) && g_head && U(kOpenWord)) {
      // The guest moves the depth word for a moment while it walks its pages: the deepest page of the last tenth of a second counts.
      int depth = 0;
      const uint32_t page = TopPage(&depth);
      List l;
      if (page && (depth >= depth_ || now - depth_time_ > std::chrono::milliseconds(100)) && Read(page, l)) {
        depth_ = depth; depth_time_ = now;
        field_ = field;
        if (l.page != list_.page) { glide_ = float(l.lit); turn_ = 0.f; scroll_ = -1.f; }
        list_ = std::move(l);
        seen_ = now;
      }
      // A page this menu cannot read (or one it has not read for a moment): the game's own list shows, never an old one of ours.
      if (page && page == list_.page) seen_ = now;
      up = !list_.items.empty() && now - seen_ < std::chrono::milliseconds(220);
    } else {
      depth_ = 0;
      if (alpha_ <= 0.f) list_ = {};
    }
    if (up && field_) { g_field_page = list_.page; g_field_ms = NowMs(); }
    Log(up);
    alpha_ = std::clamp(alpha_ + (up ? dt / 0.10f : -dt / 0.10f), 0.f, 1.f);
    turn_ = std::min(1.f, turn_ + dt / 0.16f);
    if (alpha_ <= 0.f || (!field_ && !Ensure(art_))) return;
    Draw(io);
  }

 private:
  void Draw(ImGuiIO& io) {
    const float s = std::min(io.DisplaySize.x / 1280.f, io.DisplaySize.y / 720.f);
    const ImVec2 at((io.DisplaySize.x - 1280.f * s) * .5f, (io.DisplaySize.y - 720.f * s) * .5f);
    auto P = [&](float x, float y) { return ImVec2(at.x + x * s, at.y + y * s); };
    const int a = int(std::lround(alpha_ * 255.f));
    ImDrawList* d = ImGui::GetForegroundDrawList();
    const int count = int(list_.items.size()), shown = std::min(count, 9);
    const float gap = field_ ? 46.f : 56.f, row = shown ? std::min(gap, 440.f / float(shown)) : gap;
    if (field_) Panel(d, P, s, a, 232.f + row * shown);
    else {
      d->AddRectFilled(ImVec2(0, 0), io.DisplaySize, IM_COL32(0, 0, 0, a));
      d->AddImage(reinterpret_cast<ImTextureID>(art_.texture.get()), P(0, 0), P(1280, 720), ImVec2(0, 0), ImVec2(1, 1), IM_COL32(255, 255, 255, a));
    }
    auto text = [&](ImFont* f, float size, float x, float y, ImU32 c, const std::string& t, float k = 1.f) {
      d->AddText(f, size * s, ImVec2(P(x, y).x + 1.6f * s, P(x, y).y + 1.8f * s), IM_COL32(0, 0, 0, int(a * k * 170 / 255)), t.c_str());
      d->AddText(f, size * s, P(x, y), c, t.c_str());
    };
    std::string title = list_.title;
    for (char& c : title) c = char(toupper(c));
    if (title.empty()) title = "MENU";
    const float tw = g_head->CalcTextSizeA(30.f * s, FLT_MAX, 0, title.c_str()).x / s;
    text(g_head, 30, 50, 192, IM_COL32(196, 206, 222, a), title);
    d->AddRectFilledMultiColor(P(62 + tw, 210), P(62 + tw + 130, 212), IM_COL32(225, 30, 45, a), IM_COL32(225, 30, 45, 0), IM_COL32(225, 30, 45, 0), IM_COL32(225, 30, 45, a));
    const int n = int(list_.items.size()), lit = list_.lit;
    if (!n) return;
    const float slide = (1.f - turn_) * (1.f - turn_) * 26.f;
    // Up to nine rows at once; a longer list (32 teams, years) rolls so the lit row stays in the middle.
    const int room = std::min(n, 9);
    const float step = row, top0 = 232.f;
    glide_ += (float(lit) - glide_) * std::min(1.f, ImGui::GetIO().DeltaTime * 18.f);
    if (std::fabs(glide_ - lit) > 3.f) glide_ = float(lit);
    const float want = std::clamp(float(lit) - 4.f, 0.f, float(n - room));
    scroll_ = scroll_ < 0.f || std::fabs(want - scroll_) > 4.f ? want : scroll_ + (want - scroll_) * std::min(1.f, ImGui::GetIO().DeltaTime * 14.f);
    const float top = top0 - scroll_ * step;
    {  // the lit bar slides to its row
      const float y = top + glide_ * step, h = step - 6.f, k = 13.f, w = 322.f, x = 22.f;
      const ImVec2 q[4] = {P(x + k, y), P(x + w, y), P(x + w - k, y + h), P(x, y + h)};
      for (int g = 5; g > 0; --g) d->AddPolyline(q, 4, IM_COL32(40, 140, 255, a * (6 - g) / 34), ImDrawFlags_Closed, g * 3.2f * s);
      d->AddConvexPolyFilled(q, 4, IM_COL32(9, 52, 126, a * 236 / 255));
      const ImVec2 u[4] = {P(x + k, y), P(x + w, y), P(x + w - k * .5f, y + h * .5f), P(x + k * .5f, y + h * .5f)};
      d->AddConvexPolyFilled(u, 4, IM_COL32(48, 128, 235, a * 70 / 255));
      d->AddPolyline(q, 4, IM_COL32(74, 164, 255, a), ImDrawFlags_Closed, 2.0f * s);
      const ImVec2 r[4] = {P(x + k + 3, y + 3), P(x + k + 15, y + 3), P(x + 15 + 1.5f, y + h - 3), P(x + 3 + 1.5f, y + h - 3)};
      d->AddConvexPolyFilled(r, 4, IM_COL32(230, 28, 44, a));
    }
    for (int i = 0; i < n; ++i) {
      const float edge = std::min(float(i) - scroll_, scroll_ + float(room) - 1.f - float(i));  // rows fade out past the ends
      if (edge < -.75f) continue;
      const float show = std::clamp(1.f + edge * 1.4f, 0.f, 1.f);
      std::string t = list_.items[i].name;
      for (char& c : t) c = char(toupper(c));
      const float on = std::clamp(1.f - std::fabs(glide_ - i), 0.f, 1.f), size = std::min(37.f, step * .78f) + 4.f * on, y = top + i * step + (step - 6.f - size) * .5f;
      text(g_head, size, 46.f + 12.f * on - slide, y, list_.items[i].grey ? IM_COL32(150, 160, 178, int(a * show * turn_ * .62f)) : IM_COL32(255, 255, 255, int(a * show * turn_ * (214 + 41 * on) / 255)), t, show);
      if (on < .5f && edge >= -.01f && float(i) < scroll_ + float(room) - 1.01f && i + 1 < n && std::fabs(glide_ - i - 1) > .5f) d->AddRectFilled(P(42, top + (i + 1) * step - 3), P(312, top + (i + 1) * step - 2), IM_COL32(255, 255, 255, a * 42 / 255));
    }
    if (n > room) {  // where in the list
      const float h = step * room - 6.f, bar = std::max(24.f, h * room / n), y = top0 + (h - bar) * scroll_ / float(n - room);
      d->AddRectFilled(P(10, top0), P(13, top0 + h), IM_COL32(255, 255, 255, a * 34 / 255));
      d->AddRectFilled(P(10, y), P(13, y + bar), IM_COL32(74, 164, 255, a));
    }
    const float by = field_ ? top0 + step * room + 26.f : 695.f;
    auto button = [&](float x, const char* k, ImU32 c, const char* t) {
      d->AddCircle(P(x, by), 11.f * s, c, 24, 2.f * s);
      const ImVec2 z = g_text->CalcTextSizeA(17.f * s, FLT_MAX, 0, k);
      d->AddText(g_text, 17.f * s, ImVec2(P(x, by).x - z.x * .5f, P(x, by).y - z.y * .5f), c, k);
      text(g_head, 24, x + 19, by - 13.f, IM_COL32(236, 240, 248, a), t);
    };
    button(40, "A", IM_COL32(118, 208, 66, a), "SELECT");
    button(146, "B", IM_COL32(236, 56, 56, a), "BACK");
  }
  // The title screen's own prompt: a clean, breathing "PRESS (A) TO START" at the bottom, in place of the stock
  // blinking "Press START" (boot_speed.cpp hides that and tells us the title is up and past its logo intro).
  void DrawTitlePrompt(ImGuiIO& io) {
    if (!NptTitlePromptOn() || !g_head) return;
    const int64_t t = NowMs();
    if (t - NptTitleFrameMs() > 160 || t - NptPressStartMs() > 3500) return;
    const float s = std::min(io.DisplaySize.x / 1280.f, io.DisplaySize.y / 720.f);
    const ImVec2 origin((io.DisplaySize.x - 1280.f * s) * .5f, (io.DisplaySize.y - 720.f * s) * .5f);
    auto P = [&](float x, float y) { return ImVec2(origin.x + x * s, origin.y + y * s); };
    ImDrawList* d = ImGui::GetForegroundDrawList();
    const float pulse = .5f + .5f * std::sin(float(t % 1600) / 1600.f * 6.2831853f - 1.5708f);  // 1.6 s breathing
    const int a = int(std::lround(150.f + 105.f * pulse));                                       // 150..255
    const float cy = 642.f, sz = 31.f, pad = 12.f, gd = 34.f;  // word top, size, gaps, glyph space
    const char *w1 = "PRESS", *w2 = "TO START";
    const float w1w = g_head->CalcTextSizeA(sz * s, FLT_MAX, 0, w1).x / s;
    const float w2w = g_head->CalcTextSizeA(sz * s, FLT_MAX, 0, w2).x / s;
    const float total = w1w + pad + gd + pad + w2w, x0 = 640.f - total * .5f;
    const float bx0 = x0 - 120.f, bx1 = 640.f + total * .5f + 120.f, by0 = cy - 10.f, by1 = cy + sz + 10.f;
    d->AddRectFilledMultiColor(P(bx0, by0), P(640.f, by1), IM_COL32(6, 9, 15, 0), IM_COL32(6, 9, 15, a * 118 / 255), IM_COL32(6, 9, 15, a * 118 / 255), IM_COL32(6, 9, 15, 0));
    d->AddRectFilledMultiColor(P(640.f, by0), P(bx1, by1), IM_COL32(6, 9, 15, a * 118 / 255), IM_COL32(6, 9, 15, 0), IM_COL32(6, 9, 15, 0), IM_COL32(6, 9, 15, a * 118 / 255));
    auto word = [&](const char* tx, float wx) {
      d->AddText(g_head, sz * s, ImVec2(P(wx, cy).x + 1.7f * s, P(wx, cy).y + 1.9f * s), IM_COL32(0, 0, 0, a * 190 / 255), tx);
      d->AddText(g_head, sz * s, P(wx, cy), IM_COL32(238, 242, 250, a), tx);
    };
    word(w1, x0);
    const float gcx = x0 + w1w + pad + gd * .5f, gcy = cy + sz * .5f, gr = 15.5f;  // the A button, centred on the words
    d->AddCircleFilled(P(gcx, gcy), gr * s, IM_COL32(18, 26, 16, a * 235 / 255), 30);
    for (int g = 5; g > 0; --g) d->AddCircle(P(gcx, gcy), gr * s, IM_COL32(118, 208, 66, a * (6 - g) / 40), 30, g * 2.3f * s);
    d->AddCircle(P(gcx, gcy), gr * s, IM_COL32(126, 216, 74, a), 30, 2.6f * s);
    const ImVec2 az = g_text->CalcTextSizeA(21.f * s, FLT_MAX, 0, "A");
    d->AddText(g_text, 21.f * s, ImVec2(P(gcx, gcy).x - az.x * .5f, P(gcx, gcy).y - az.y * .5f), IM_COL32(205, 242, 176, a), "A");
    word(w2, x0 + w1w + pad + gd + pad);
  }
  // The plate behind the pause menu: dark blue glass with a slanted end, a red and a blue edge, over the game's picture.
  template <class F> void Panel(ImDrawList* d, F P, float s, int a, float bottom) {
    const float y0 = 180.f, y1 = bottom + 52.f, w = 372.f, k = 34.f;
    const ImVec2 q[4] = {P(0, y0), P(w + k, y0), P(w, y1), P(0, y1)};
    d->AddConvexPolyFilled(q, 4, IM_COL32(5, 12, 30, a * 232 / 255));
    d->AddRectFilledMultiColor(P(0, y0), P(w * .8f, y1), IM_COL32(20, 62, 140, a * 120 / 255), IM_COL32(20, 62, 140, 0), IM_COL32(6, 18, 48, 0), IM_COL32(6, 18, 48, a * 120 / 255));
    const ImVec2 r[4] = {P(w + k + 5, y0), P(w + k + 13, y0), P(w + 13, y1), P(w + 5, y1)};
    d->AddConvexPolyFilled(r, 4, IM_COL32(230, 28, 44, a));
    const ImVec2 b[4] = {P(w + k + 17, y0), P(w + k + 20, y0), P(w + 20, y1), P(w + 17, y1)};
    d->AddConvexPolyFilled(b, 4, IM_COL32(74, 164, 255, a));
    d->AddLine(P(0, y0), P(w + k, y0), IM_COL32(74, 164, 255, a * 190 / 255), 2.f * s);
    d->AddLine(P(0, y1), P(w, y1), IM_COL32(74, 164, 255, a * 190 / 255), 2.f * s);
  }
  bool Ensure(Picture& p) {
    if (p.texture) return true;
    if (p.failed) return false;
    auto* drawer = immediate_ ? immediate_() : nullptr;
    if (!drawer) return false;
    p.failed = true;
    std::ifstream in(p.path, std::ios::binary | std::ios::ate);
    const auto size = in.tellg();
    if (size <= 0) return false;
    std::vector<uint8_t> b(size_t(size), 0);
    in.seekg(0);
    if (!in.read(reinterpret_cast<char*>(b.data()), b.size())) return false;
    int w = 0, h = 0;
    auto rgba = rex::ui::DecodeImageRGBA(b.data(), b.size(), w, h);
    if (rgba.empty() || w <= 0 || h <= 0) return false;
    p.texture = drawer->CreateTexture(uint32_t(w), uint32_t(h), rex::ui::ImmediateTextureFilter::kLinear, false, rgba.data());
    p.failed = !p.texture;
    return p.texture != nullptr;
  }
  void Log(bool up) {  // tests: which list is open
    const std::string dir = REXCVAR_GET(npt_test_dir);
    if (dir.empty()) return;
    const uint64_t key = up ? uint64_t(list_.page) << 16 | uint32_t(list_.lit) << 8 | uint32_t(list_.level) : uint64_t(TopPage()) << 1;
    if (key == logged_) return;
    if (!up && key != waiting_) { waiting_ = key; return; }
    logged_ = key;
    if (std::FILE* f = _wfopen((std::filesystem::path(dir) / "menu.txt").c_str(), L"a")) {
      if (!up) {
        const uint32_t t = TopPage();
        std::fprintf(f, "page %08X \"%s\" open word %u mode %d options %d select %d phase %d stadium %08X:", t, Wide(U(t)).c_str(), U(kOpenWord), int(U(0x84F38418)), int(U(0x84F3F8F8)), int(U(0x84E5D780)), int(U(0x84F38418 + 4)), U(0x84F3F7DC));
        for (int i = 0; i < 24; ++i) std::fprintf(f, " %08X", U(t + i * 4));
        std::fputc('\n', f);
      }
      else {
        std::fprintf(f, "list %08X \"%s\" level %d lit %d:", list_.page, list_.title.c_str(), list_.level, list_.lit);
        for (const Item& i : list_.items) std::fprintf(f, " %s%s |", i.name.c_str(), i.grey ? "(grey)" : "");
        std::fputc('\n', f);
      }
      std::fclose(f);
    }
  }
  std::function<rex::ui::ImmediateDrawer*()> immediate_;
  Picture art_;
  List list_;
  std::chrono::steady_clock::time_point last_ = std::chrono::steady_clock::now(), depth_time_{}, seen_{};
  float alpha_ = 0.f, glide_ = 0.f, turn_ = 1.f, scroll_ = 0.f;
  int depth_ = 0;
  bool field_ = false;
  uint64_t logged_ = ~0ull, waiting_ = 0;
};
std::unique_ptr<Menu> g_menu;
}  // namespace

void NptMenuConfigureFonts(ImFontAtlas* atlas) {
  const auto dir = rex::filesystem::GetExecutableFolder() / "data" / "menu";
  std::error_code ec;
  const std::string head = (dir / "BarlowCondensed-BoldItalic.ttf").string(), text = (dir / "BarlowCondensed-SemiBold.ttf").string();
  if (std::filesystem::exists(head, ec)) g_head = atlas->AddFontFromFileTTF(head.c_str(), 72.f);
  if (std::filesystem::exists(text, ec)) g_text = atlas->AddFontFromFileTTF(text.c_str(), 40.f);
  if (!g_text) g_text = g_head;
}
ImFont* NptFontHead() { return g_head; }
ImFont* NptFontText() { return g_text; }
void NptPlayBoardCreate(rex::ui::ImGuiDrawer* drawer);  // npt_playcall.cpp
void NptMenuCreate(rex::ui::ImGuiDrawer* drawer, std::function<rex::ui::ImmediateDrawer*()> immediate) {
  NptPlayBoardCreate(drawer);
  if (drawer && !g_menu) g_menu = std::make_unique<Menu>(drawer, std::move(immediate));
}

// From the game's own menu update (menu_speed.cpp, 0x846F9610: guest thread, once a frame): the first time Team Select is up
// after the start, the main menu opens over it, so the game begins with its main menu.
void NptMenuGuestFrame() {
  static bool done = false;
  static int steady = 0;
  if (done || !REXCVAR_GET(npt_menu) || !g_head) return;
  if (rex::cvar::GetFlagByName("apf_auto_demo") == "true") { done = true; return; }
  if (U(kNav + 88) == 0 || TopPage() != kTeamSelect || U(kOpenWord) || OnField()) { steady = 0; return; }
  if (++steady < 25) return;
  done = true;
  auto* thread = rex::runtime::ThreadState::Get();
  auto* dispatcher = rex::system::kernel_state()->function_dispatcher();
  if (!thread || !dispatcher) return;
  uint64_t args[2] = {kNav, kMainMenu + 8};
  dispatcher->ExecuteTrap(thread, 0x846F5518, args, 2);
}

// 0x846EF6F4 / 0x846EF710 in the menu scenes' drawing (846EF638: the scene's pieces one by one; r27 = the Nav, r31 = the piece),
// before and after the call that draws one plain piece. On the field the pieces of the list under our pause menu ("quicknav...")
// are drawn far off the picture. They have to be drawn: with none of them the game's picture behind stays black.
static uint32_t g_moved = 0, g_moved_x = 0;
void NptNavPiece_846EF6F4(PPCRegister& r27, PPCRegister& r31) {
  g_moved = 0;
  if (r27.u32 != kNav || NowMs() - g_field_ms > 120 || !U(kOpenWord) || !OnField()) return;
  if (TopPage() != g_field_page || !Wide(U(U(r31.u32 + 84))).starts_with("quicknav")) return;
  g_moved = r31.u32 + 16;
  g_moved_x = U(g_moved);
  rex::memory::store_and_swap<float>(Mem()->TranslateVirtual<uint8_t*>(g_moved), 50000.f);
}
void NptNavPiece_846EF710() {
  if (g_moved) rex::memory::store_and_swap<uint32_t>(Mem()->TranslateVirtual<uint8_t*>(g_moved), g_moved_x);
  g_moved = 0;
}
