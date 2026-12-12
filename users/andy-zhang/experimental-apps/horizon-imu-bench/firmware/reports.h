/* SHTP single read and SH-2 Game Rotation Vector decoder for main.c.
 * Include after transfer and serial helpers. A 1024-byte buffer is required.
 * Emits Q14 xyzw lines. No multi-cargo reassembly or sensor calibration. */
static unsigned cargo_size(const uint8_t *p) {
    return (p[0]+256u*p[1])&0x7fff;
}
static unsigned read_size(const uint8_t *p) {
    unsigned n=cargo_size(p);
    return n<4 || n>1024 ? 4 : n;
}
static int reports(const uint8_t *p, int n) {
    if (n<5 || n>1024 || cargo_size(p)!=(unsigned)n || p[2]!=3 || (p[1]&128)) return 0;
    int count=0;
    for (int i=4;i<n;) {
        if (p[i]==0xfb || p[i]==0xfa) { i+=5; continue; }
        if (p[i]!=8 || i+12>n) break;
        puts_serial("Q,");
        number(p[i+1]);
        for (int j=i+4;j<i+12;j+=2) {
            send(','); number((int16_t)(p[j]+256*p[j+1]));
        }
        send(','); number(p[i+2]&3); send('\n');
        i+=12; count++;
    }
    return count;
}
