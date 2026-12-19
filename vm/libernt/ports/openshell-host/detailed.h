LONG WINAPI fail(EXCEPTION_POINTERS *e) {
  static LONG in;
  if (InterlockedIncrement(&in) > 1)
    ExitProcess(70);
  char l[500], p[MAX_PATH];
  EXCEPTION_RECORD *r = e->ExceptionRecord;
  MEMORY_BASIC_INFORMATION m;
  VirtualQuery(r->ExceptionAddress, &m, sizeof(m));
  GetModuleFileNameA(m.AllocationBase, p, MAX_PATH);
  sprintf(l, "Exception %08lx %s+%Ix flags %lu", r->ExceptionCode, p,
          (ULONG_PTR)r->ExceptionAddress - (ULONG_PTR)m.AllocationBase,
          r->ExceptionFlags);
  logp(l);
  for (int i = 0; i < r->NumberParameters && i < 4; i++) {
    char b[82] = {0};
    SIZE_T n = 0;
    ReadProcessMemory(GetCurrentProcess(), (void *)r->ExceptionInformation[i],
                      b, 80, &n);
    for (int j = 0; j < 80 && b[j]; j++)
      if (b[j] < 32 || b[j] > 126)
        b[j] = '.';
    sprintf(l, "arg%d %Ix %.80s", i, r->ExceptionInformation[i], b);
    logp(l);
  }
  ExitProcess(71);
  return EXCEPTION_EXECUTE_HANDLER;
}
