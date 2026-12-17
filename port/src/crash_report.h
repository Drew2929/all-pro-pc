// apf2k8: log host crashes (exception code, address, module offset, host stack) before dying,
// so a silent exit leaves a trace in run-log.txt.
#pragma once
#include <rex/logging.h>
#include <rex/logging/macros.h>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <string>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

namespace crash_report {
#ifdef _WIN32
inline std::string Where(const void* address) {
  HMODULE module = nullptr;
  if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                          static_cast<LPCWSTR>(address), &module) || !module)
    return fmt::format("0x{:X}", reinterpret_cast<uintptr_t>(address));
  char path[MAX_PATH] = {};
  GetModuleFileNameA(module, path, MAX_PATH);
  std::string name = path;
  auto slash = name.find_last_of("\\/");
  if (slash != std::string::npos) name = name.substr(slash + 1);
  return fmt::format("{}+0x{:X}", name, reinterpret_cast<uintptr_t>(address) - reinterpret_cast<uintptr_t>(module));
}

inline void Report(EXCEPTION_POINTERS* info, const char* kind) {
  static volatile LONG reported = 0;
  if (InterlockedExchange(&reported, 1)) return;
  const EXCEPTION_RECORD* r = info->ExceptionRecord;
  std::string detail;
  if (r->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && r->NumberParameters >= 2)
    detail = fmt::format(", {} of 0x{:X}", r->ExceptionInformation[0] == 0 ? "read" : r->ExceptionInformation[0] == 8 ? "execute" : "write", r->ExceptionInformation[1]);
  REXLOG_CRITICAL("CRASH ({}): exception 0x{:08X} at {} on thread {}{}", kind, uint32_t(r->ExceptionCode), Where(r->ExceptionAddress), GetCurrentThreadId(), detail);
  void* frames[32] = {};
  USHORT n = RtlCaptureStackBackTrace(0, 32, frames, nullptr);
  for (USHORT i = 0; i < n; ++i) REXLOG_CRITICAL("CRASH stack {}: {}", i, Where(frames[i]));
  if (auto logger = rex::GetLogger()) logger->flush();
}

inline LONG WINAPI Unhandled(EXCEPTION_POINTERS* info) { Report(info, "unhandled"); return EXCEPTION_CONTINUE_SEARCH; }
inline LONG WINAPI Vectored(EXCEPTION_POINTERS* info) {
  DWORD code = info->ExceptionRecord->ExceptionCode;
  if (code == 0xC0000374 || code == 0xC0000409 || code == EXCEPTION_STACK_OVERFLOW || code == EXCEPTION_INT_DIVIDE_BY_ZERO)
    Report(info, "vectored");
  return EXCEPTION_CONTINUE_SEARCH;
}
inline void OnTerminate() {
  std::string what = "unknown";
  if (auto cur = std::current_exception()) { try { std::rethrow_exception(cur); } catch (const std::exception& e) { what = e.what(); } catch (...) { what = "non-standard"; } }
  REXLOG_CRITICAL("CRASH (uncaught C++ exception): {}", what);
  if (auto logger = rex::GetLogger()) logger->flush();
  std::abort();
}
inline void Install() {
  SetUnhandledExceptionFilter(Unhandled);
  AddVectoredExceptionHandler(0, Vectored);
  std::set_terminate(OnTerminate);
}
#else
inline void Install() {}
#endif
}  // namespace crash_report
