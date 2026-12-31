extern void *dlopen(const char*, int); void *dependency_probe(void) { return dlopen(0,0); }
