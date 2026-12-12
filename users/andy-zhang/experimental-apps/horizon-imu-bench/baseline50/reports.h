/* SHTP split read and SH-2 Game Rotation Vector decoder for main.c.
 * Include after transfer and serial helpers. A 1024-byte buffer is required.
 * Emits Q14 xyzw lines. No multi-cargo reassembly or sensor calibration. */
static int packet(unsigned addr, uint8_t *p) {
    if (!transfer(addr,1,p,4)) return -1;
    unsigned n=(p[0]+256u*p[1])&0x7fff;
    if (n<5 || n>1024) return -1;
    /* Our header-only read starts an I2C split. The BNO086 marks the
     * repeated header as a continuation and increments its transport seq.
     * Only the FIRST header tells whether the original cargo was split. */
    uint8_t original_flags=p[1], channel=p[2];
    if (!transfer(addr,1,p,n) || ((p[0]+256u*p[1])&0x7fff)!=n || p[2]!=channel)
        return -1;
    p[1]=original_flags;
    return n;
}
static int reports(const uint8_t *p, int n) {
    if (n<5 || p[2]!=3 || (p[1]&128)) return 0;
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
