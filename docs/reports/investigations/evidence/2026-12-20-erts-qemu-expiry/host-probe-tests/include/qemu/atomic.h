#define qatomic_read(p) __atomic_load_n(p,__ATOMIC_SEQ_CST)
#define qatomic_set(p,v) __atomic_store_n(p,v,__ATOMIC_SEQ_CST)
#define qatomic_fetch_inc(p) __atomic_fetch_add(p,1,__ATOMIC_SEQ_CST)
