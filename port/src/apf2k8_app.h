// apf2k8 - ReXGlue Recompiled Project
//
// Customize your app by overriding virtual hooks from rex::ReXApp.

#pragma once

#include <rex/rex_app.h>
#include "crash_report.h"
#include "game_settings_dialog.h"
#include <rex/ui/keybinds.h>
#include <rex/cvar.h>

class Apf2k8App : public rex::ReXApp {
 public:
  using rex::ReXApp::ReXApp;

  static std::unique_ptr<rex::ui::WindowedApp> Create(
      rex::ui::WindowedAppContext& ctx) {
    return std::unique_ptr<Apf2k8App>(new Apf2k8App(ctx, "apf2k8",
        PPCImageConfig));
  }

  // Use the SDK's Xenos GPU emulation plugin (rexgpu-xenos.dll next to the exe), like Hell's Gate.
  void OnPreSetup(rex::RuntimeConfig& config) override {
    crash_report::Install();
    config.gpu_plugin = "xenos";
    // Keyboard works as a controller (SDK default layout: WASD sticks, Space=A, Backspace=B,
    // L=X, P=Y, Return=Start, Tab=Back) unless the user set mnk_mode themselves.
    if (rex::cvar::GetFlagSource("mnk_mode") == rex::cvar::Source::kDefault) rex::cvar::SetFlagByName("mnk_mode", "true");
    // Tab opens the Game Settings panel, so the keyboard Back button is Z only.
    if (rex::cvar::GetFlagSource("keybind_back") == rex::cvar::Source::kDefault) rex::cvar::SetFlagByName("keybind_back", "Z");
    // Defaults that tested stable on this PC (Radeon RX 9070 XT). Only applied when neither the
    // command line nor apf2k8.toml set them, so the Game Settings panel (F10) can change them.
    static constexpr std::pair<const char*, const char*> kDefaults[] = {
        {"d3d12_tiled_shared_memory", "false"}, {"d3d12_bindless", "false"},
        {"native_2x_msaa", "false"},            {"gamma_render_target_as_unorm16", "false"},
        {"render_target_path_d3d12", "rtv"},    {"guest_thread_start_delay_ms", "25"},
        {"draw_resolution_scale_x", "2"},       {"draw_resolution_scale_y", "2"},
    };
    for (const auto& [name, value] : kDefaults)
      if (rex::cvar::GetFlagSource(name) == rex::cvar::Source::kDefault) rex::cvar::SetFlagByName(name, value);
  }

  void OnConfigurePaths(rex::PathConfig& paths) override { config_path_ = paths.config_path; }

  void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override {
    rex::ui::RegisterBind("bind_game_settings", "Tab", "Toggle game settings panel", [this, drawer] {
      if (game_settings_) {
        game_settings_->RequestClose();  // deletes itself after the next draw; on_closed nulls us
      } else {
        game_settings_ = new GameSettingsDialog(
            drawer, config_path_, [this] { if (window()) window()->RequestClose(); },
            [this] { game_settings_ = nullptr; });
      }
    });
  }

  void OnShutdown() override {
    delete game_settings_;  // destructor detaches from the drawer
    game_settings_ = nullptr;
  }

 private:
  std::filesystem::path config_path_;
  GameSettingsDialog* game_settings_ = nullptr;  // self-deleting (see dialog header)

 public:
  // Override virtual hooks for customization:
  // void OnPostInitLogging() override {}
  // void OnPreSetup(rex::RuntimeConfig& config) override {}
  // void OnLoadXexImage(std::string& xex_image) override {}
  // void OnPostLoadXexImage() override {}
  // void OnPostSetup() override {}
  // void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override {}
  // std::unique_ptr<rex::ui::ImGuiDialog> CreateAchievementsOverlay() override;
  // std::unique_ptr<rex::ui::AchievementNotificationDialog>
  // CreateAchievementNotificationDialog() override;
  // void OnShutdown() override {}
  // void OnConfigurePaths(rex::PathConfig& paths) override {}
};
