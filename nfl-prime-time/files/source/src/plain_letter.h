#pragma once
// NFL Prime Time: a player's accented letter as its plain one ("JEV?N" -> "JEVON") for text drawn by the host.
#include <cstdint>
inline char PlainLetter(uint32_t c) {
  if (c >= 32 && c < 127) return char(c);
  static const char kLatin[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYTsaaaaaaaceeeeiiiidnooooo/ouuuuyty";  // U+00C0 .. U+00FF
  if (c >= 0xC0 && c <= 0xFF) return kLatin[c - 0xC0];
  if (c == 0x2018 || c == 0x2019 || c == 0xB4) return '\'';
  if (c == 0x2013 || c == 0x2014) return '-';
  if (c == 0xA0) return ' ';
  switch (c) {
    case 0x106: case 0x10C: return 'C'; case 0x107: case 0x10D: return 'c'; case 0x160: return 'S'; case 0x161: return 's';
    case 0x17D: return 'Z'; case 0x17E: return 'z'; case 0x141: return 'L'; case 0x142: return 'l'; case 0x12A: return 'I'; case 0x12B: return 'i';
    case 0x100: return 'A'; case 0x101: return 'a'; case 0x14C: return 'O'; case 0x14D: return 'o'; case 0x16A: return 'U'; case 0x16B: return 'u'; case 0x112: return 'E'; case 0x113: return 'e';
  }
  return '?';
}
