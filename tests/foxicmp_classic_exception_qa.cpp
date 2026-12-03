// Debug only a directly owned private Classic child. No installed processes.
#define wmain snapshot_original_main
#include "classic_thread_snapshot.cpp"
#undef wmain
#include <fstream>

int wmain(int argc, wchar_t** argv) {
    DWORD pid = 0;
    bool attached = false;
    try {
        check(argc == 6, "Expected PID EXACT_EXE SYMBOL_DIR READY OUTPUT");
        pid = std::stoul(argv[1]);
        check(parent(pid) == parent(GetCurrentProcessId()), "Not an owned sibling child");
        Handle process(OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, FALSE, pid));
        check(process.h != nullptr, "Open owned child");
        wchar_t image[32768]; DWORD size = 32768;
        check(QueryFullProcessImageNameW(process.h, 0, image, &size), "Query owned child image");
        check(!_wcsicmp(std::wstring(image, size).c_str(), argv[2]), "Wrong child image");
        check(std::wstring(argv[2]).find(L"foxicmp-classic-runtime-") != std::wstring::npos, "Not a private test copy");
        check(DebugActiveProcess(pid), "Attach owned child debugger");
        attached = true;
        check(DebugSetProcessKillOnExit(FALSE), "Preserve child if diagnostic exits");
        std::ofstream(std::filesystem::path(argv[4])) << "ready\n";
        const auto deadline = GetTickCount64() + 120000;
        while (GetTickCount64() < deadline) {
            DEBUG_EVENT event{};
            if (!WaitForDebugEventEx(&event, 500)) continue;
            DWORD disposition = DBG_CONTINUE;
            bool done = false;
            if (event.dwDebugEventCode == EXCEPTION_DEBUG_EVENT) {
                const auto code = event.u.Exception.ExceptionRecord.ExceptionCode;
                disposition = code == EXCEPTION_BREAKPOINT ? DBG_CONTINUE : DBG_EXCEPTION_NOT_HANDLED;
                if (!event.u.Exception.dwFirstChance) {
                    auto result = capture(pid, argv[2], utf8(argv[3]));
                    result.AddMember("exceptionCode", uint32_t(code), result.GetAllocator());
                    rapidjson::StringBuffer output;
                    rapidjson::Writer<rapidjson::StringBuffer> writer(output);
                    result.Accept(writer);
                    std::ofstream(std::filesystem::path(argv[5])) << output.GetString();
                    done = true;
                }
            } else if (event.dwDebugEventCode == LOAD_DLL_DEBUG_EVENT) {
                if (event.u.LoadDll.hFile) CloseHandle(event.u.LoadDll.hFile);
            } else if (event.dwDebugEventCode == CREATE_PROCESS_DEBUG_EVENT) {
                if (event.u.CreateProcessInfo.hFile) CloseHandle(event.u.CreateProcessInfo.hFile);
            } else if (event.dwDebugEventCode == EXIT_PROCESS_DEBUG_EVENT) {
                done = true;
            }
            check(ContinueDebugEvent(event.dwProcessId, event.dwThreadId, disposition), "Continue owned debug event");
            if (done) break;
        }
        DebugActiveProcessStop(pid);
        return 0;
    } catch (const std::exception& error) {
        if (attached) DebugActiveProcessStop(pid);
        std::cerr << error.what() << std::endl;
        return 1;
    }
}
