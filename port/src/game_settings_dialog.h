// apf2k8: in-game "Game Settings" panel (Tab). A short, player-facing subset of the engine
// settings; writes to the same apf2k8.toml the developer panel (F4) uses.
#pragma once
#include <rex/cvar.h>
#include <rex/ui/imgui_dialog.h>
#include <imgui.h>
#include <cstdio>
#include <filesystem>
#include <functional>
#include <string>

class GameSettingsDialog : public rex::ui::ImGuiDialog {
 public:
  // The dialog deletes itself when closed (engine behaviour); on_closed lets the owner drop
  // its pointer. Never hold it in a unique_ptr.
  GameSettingsDialog(rex::ui::ImGuiDrawer* drawer, std::filesystem::path config_path,
                     std::function<void()> on_exit_game = nullptr,
                     std::function<void()> on_closed = nullptr)
      : rex::ui::ImGuiDialog(drawer), config_path_(std::move(config_path)),
        on_exit_game_(std::move(on_exit_game)), on_closed_(std::move(on_closed)) {
    start_scale_ = scale_ = GetInt("draw_resolution_scale_x", 1);
    start_fullscreen_ = fullscreen_ = GetBool("fullscreen", true);
    vsync_ = GetBool("vsync", true);
    aniso_ = GetInt("anisotropic_override", 3);
    grade_ = GetBool("apf_grade", false);
    bloom_ = GetFloat("apf_bloom", 0.35f);
    contrast_ = GetFloat("apf_contrast", 1.1f);
    saturation_ = GetFloat("apf_saturation", 1.15f);
    vignette_ = GetFloat("apf_vignette", 0.25f);
    sharpen_ = GetFloat("apf_sharpen", 0.3f);
    weather_ = GetInt("apf_weather", 0);
    weather_density_ = GetFloat("apf_weather_density", 0.5f);
    weather_wind_ = GetFloat("apf_weather_wind", 0.3f);
  }

  void RequestClose() { Close(); }

 protected:
  void OnClose() override {
    if (on_closed_) on_closed_();
  }

  void OnDraw(ImGuiIO& io) override {
    ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f),
                            ImGuiCond_Appearing, ImVec2(0.5f, 0.5f));
    ImGui::SetNextWindowSize(ImVec2(460, 0), ImGuiCond_Appearing);
    ImGui::SetNextWindowBgAlpha(0.92f);
    if (!ImGui::Begin("Game Settings##apf2k8", nullptr,
                      ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_AlwaysAutoResize)) {
      ImGui::End();
      return;
    }

    ImGui::SeparatorText("Graphics");
    static const char* kScales[] = {"1x  (1280x720, original)", "2x  (2560x1440)",
                                    "3x  (3840x2160, 4K)", "4x  (5120x2880)"};
    int idx = scale_ - 1;
    ImGui::SetNextItemWidth(260);
    if (ImGui::Combo("Render resolution", &idx, kScales, 4)) scale_ = idx + 1;

    static const char* kAniso[] = {"Game default", "Off", "2x", "4x", "8x", "16x"};
    // anisotropic_override: -1 no override, 0 off, 1 = 1x, 2 = 2x, 3 = 4x, 4 = 8x, 5 = 16x
    int aidx = aniso_ < 0 ? 0 : (aniso_ <= 1 ? 1 : aniso_);
    ImGui::SetNextItemWidth(260);
    if (ImGui::Combo("Texture filtering", &aidx, kAniso, 6)) aniso_ = aidx == 0 ? -1 : (aidx == 1 ? 0 : aidx);

    ImGui::Checkbox("Fullscreen", &fullscreen_);
    ImGui::Checkbox("VSync (smooth, no tearing)", &vsync_);

    ImGui::SeparatorText("Look (applies instantly)");
    bool look_changed = false;
    look_changed |= ImGui::Checkbox("Enhanced look (bloom, contrast, colour)", &grade_);
    if (grade_) {
      ImGui::SetNextItemWidth(260);
      look_changed |= ImGui::SliderFloat("Bloom", &bloom_, 0.0f, 1.5f, "%.2f");
      ImGui::SetNextItemWidth(260);
      look_changed |= ImGui::SliderFloat("Contrast", &contrast_, 0.7f, 1.6f, "%.2f");
      ImGui::SetNextItemWidth(260);
      look_changed |= ImGui::SliderFloat("Colour", &saturation_, 0.5f, 1.8f, "%.2f");
      ImGui::SetNextItemWidth(260);
      look_changed |= ImGui::SliderFloat("Vignette", &vignette_, 0.0f, 1.0f, "%.2f");
      ImGui::SetNextItemWidth(260);
      look_changed |= ImGui::SliderFloat("Sharpen", &sharpen_, 0.0f, 1.5f, "%.2f");
      static const char* kWeather[] = {"None", "Snow", "Rain"};
      ImGui::SetNextItemWidth(260);
      look_changed |= ImGui::Combo("Weather", &weather_, kWeather, 3);
      if (weather_ != 0) {
        ImGui::SetNextItemWidth(260);
        look_changed |= ImGui::SliderFloat("Weather amount", &weather_density_, 0.05f, 1.0f, "%.2f");
        ImGui::SetNextItemWidth(260);
        look_changed |= ImGui::SliderFloat("Wind", &weather_wind_, -1.0f, 1.0f, "%.2f");
      }
    }
    if (look_changed) ApplyLook();

    ImGui::SeparatorText("Keyboard controls");
    ImGui::TextUnformatted(
        "Move: W A S D      Camera/right stick: arrow keys\n"
        "A: Space   B: Backspace   X: L   Y: P\n"
        "LT: Q   RT: E   LB: 1   RB: 3\n"
        "Start: Enter   Back: Z   D-pad: Shift + arrows");

    ImGui::SeparatorText("Overlays");
    ImGui::TextUnformatted("Tab this panel   F3 FPS / stats   F4 all engine settings");

    const bool needs_restart = scale_ != start_scale_ || fullscreen_ != start_fullscreen_;
    ImGui::Separator();
    if (ImGui::Button("Save", ImVec2(110, 0))) {
      Apply();
      rex::cvar::SaveConfig(config_path_);
      saved_ = true;
    }
    ImGui::SameLine();
    if (ImGui::Button("Close", ImVec2(110, 0))) Close();
    ImGui::SameLine();
    ImGui::Dummy(ImVec2(20, 0));
    ImGui::SameLine();
    if (ImGui::Button("Exit game", ImVec2(110, 0)) && on_exit_game_) on_exit_game_();
    if (saved_) {
      ImGui::SameLine();
      if (needs_restart)
        ImGui::TextColored(ImVec4(1.0f, 0.8f, 0.3f, 1.0f), "Saved - restart the game to apply");
      else
        ImGui::TextColored(ImVec4(0.5f, 1.0f, 0.5f, 1.0f), "Saved");
    }
    ImGui::End();
  }

 private:
  static int GetInt(const char* name, int fallback) {
    try { return std::stoi(rex::cvar::GetFlagByName(name)); } catch (...) { return fallback; }
  }
  static bool GetBool(const char* name, bool fallback) {
    std::string v = rex::cvar::GetFlagByName(name);
    if (v.empty()) return fallback;
    return v == "true" || v == "1";
  }
  static float GetFloat(const char* name, float fallback) {
    try { return std::stof(rex::cvar::GetFlagByName(name)); } catch (...) { return fallback; }
  }
  static std::string F(float v) { char b[32]; std::snprintf(b, sizeof(b), "%.3f", v); return b; }
  void ApplyLook() {
    rex::cvar::SetFlagByName("apf_grade", grade_ ? "true" : "false");
    rex::cvar::SetFlagByName("apf_bloom", F(bloom_));
    rex::cvar::SetFlagByName("apf_contrast", F(contrast_));
    rex::cvar::SetFlagByName("apf_saturation", F(saturation_));
    rex::cvar::SetFlagByName("apf_vignette", F(vignette_));
    rex::cvar::SetFlagByName("apf_sharpen", F(sharpen_));
    rex::cvar::SetFlagByName("apf_weather", std::to_string(weather_));
    rex::cvar::SetFlagByName("apf_weather_density", F(weather_density_));
    rex::cvar::SetFlagByName("apf_weather_wind", F(weather_wind_));
  }
  void Apply() {
    ApplyLook();
    const std::string s = std::to_string(scale_);
    rex::cvar::SetFlagByName("draw_resolution_scale_x", s);
    rex::cvar::SetFlagByName("draw_resolution_scale_y", s);
    rex::cvar::SetFlagByName("anisotropic_override", std::to_string(aniso_));
    rex::cvar::SetFlagByName("fullscreen", fullscreen_ ? "true" : "false");
    rex::cvar::SetFlagByName("vsync", vsync_ ? "true" : "false");
  }

  std::filesystem::path config_path_;
  std::function<void()> on_exit_game_;
  std::function<void()> on_closed_;
  bool grade_ = false;
  float bloom_ = 0.35f, contrast_ = 1.1f, saturation_ = 1.15f, vignette_ = 0.25f, sharpen_ = 0.3f;
  int weather_ = 0;
  float weather_density_ = 0.5f, weather_wind_ = 0.3f;
  int scale_ = 1, start_scale_ = 1, aniso_ = 3;
  bool fullscreen_ = true, start_fullscreen_ = true, vsync_ = true, saved_ = false;
};
