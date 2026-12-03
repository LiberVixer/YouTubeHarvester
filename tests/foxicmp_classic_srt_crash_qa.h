// Forced include for a private diagnostic build, never a shipping player.
#pragma once
#include "stdafx.h"
#include <exception>
#include <string>

inline const bool foxicmpSrtCrashReporter = [] {
    std::set_terminate([] {
        std::string message = "Unhandled non-standard C++ exception";
        try {
            if (std::current_exception()) std::rethrow_exception(std::current_exception());
        } catch (const std::exception& error) {
            message = std::string(typeid(error).name()) + ": " + error.what();
        } catch (int error) {
            message = "Integer exception: " + std::to_string(error);
        } catch (CException* error) {
            wchar_t text[1024]{};
            error->GetErrorMessage(text, 1024);
            char utf8[4096]{};
            WideCharToMultiByte(CP_UTF8, 0, text, -1, utf8, 4096, nullptr, nullptr);
            message = std::string("MFC exception: ") + utf8;
        } catch (...) {}
        message += "\n";
        void* frames[48]{};
        const auto count = CaptureStackBackTrace(0, 48, frames, nullptr);
        const auto base = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
        for (unsigned i = 0; i < count; ++i)
            message += std::to_string(reinterpret_cast<uintptr_t>(frames[i]) - base) + "\n";
        wchar_t path[32768]{};
        const auto length = GetEnvironmentVariableW(L"YTD_QA_CRASH_REPORT", path, 32768);
        if (length && length < 32768) {
            HANDLE file = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (file != INVALID_HANDLE_VALUE) {
                DWORD written = 0;
                WriteFile(file, message.data(), DWORD(message.size()), &written, nullptr);
                CloseHandle(file);
            }
        }
        TerminateProcess(GetCurrentProcess(), 3);
        __assume(false);
    });
    return true;
}();
