#pragma once
namespace rex { class Runtime; }
void NptTestStart(rex::Runtime* runtime);  // OnPostSetup
void NptTestFrame();                       // after each guest swap
bool NptTestSilent();                      // a test run with --audio_mute
void NptSoundPeak(float& peak);            // loudest of this game's own sound right now
