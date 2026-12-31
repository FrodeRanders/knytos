int stack_probe(unsigned n) { volatile unsigned char bytes[n]; bytes[0]=1; return bytes[n-1]; }
