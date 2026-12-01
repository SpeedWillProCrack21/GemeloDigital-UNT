#ifndef PROCESO_H
#define PROCESO_H

#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mutex>
#include <string>
#include <vector>
using namespace std;

// Ejecuta un programa de Windows (curl o PowerShell) sin ventana, le pasa texto por la entrada y devuelve lo
// que escribe. Se puede cancelar desde otro hilo.
class Proceso {
private:
    mutex candado;
    HANDLE actual;

public:
    Proceso() : actual(NULL) {}

    bool correr(const string& comando, const string& entrada, string& salida) {
        SECURITY_ATTRIBUTES sa = { sizeof(sa), NULL, TRUE };
        HANDLE leeSal, escSal, leeEnt, escEnt;
        if (!CreatePipe(&leeSal, &escSal, &sa, 0)) return false;
        if (!CreatePipe(&leeEnt, &escEnt, &sa, 0)) { CloseHandle(leeSal); CloseHandle(escSal); return false; }
        SetHandleInformation(leeSal, HANDLE_FLAG_INHERIT, 0);
        SetHandleInformation(escEnt, HANDLE_FLAG_INHERIT, 0);
        STARTUPINFOA si = {};
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = leeEnt;
        si.hStdOutput = si.hStdError = escSal;
        PROCESS_INFORMATION pi = {};
        vector<char> linea(comando.begin(), comando.end());
        linea.push_back(0);
        BOOL ok = CreateProcessA(NULL, linea.data(), NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi);
        CloseHandle(escSal);
        CloseHandle(leeEnt);
        if (!ok) { CloseHandle(leeSal); CloseHandle(escEnt); return false; }
        { lock_guard<mutex> g(candado); actual = pi.hProcess; }
        DWORD n;
        if (!entrada.empty()) WriteFile(escEnt, entrada.data(), (DWORD)entrada.size(), &n, NULL);
        CloseHandle(escEnt);
        salida.clear();
        char buf[1024];
        while (ReadFile(leeSal, buf, sizeof(buf), &n, NULL) && n > 0) salida.append(buf, n);
        WaitForSingleObject(pi.hProcess, 3000);
        DWORD codigo = 1;
        GetExitCodeProcess(pi.hProcess, &codigo);
        { lock_guard<mutex> g(candado); actual = NULL; }
        CloseHandle(pi.hProcess);
        CloseHandle(pi.hThread);
        CloseHandle(leeSal);
        return codigo == 0;
    }

    void cancelar() {
        lock_guard<mutex> g(candado);
        if (actual) TerminateProcess(actual, 1);
    }
};

#endif
