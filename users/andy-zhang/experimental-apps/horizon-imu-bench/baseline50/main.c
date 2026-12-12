/* NUCLEO-G564RE preview, see README for build. Reset HSI 64 MHz, TZ disabled.
 * Poll BNO086 over open-drain GPIO I2C. USART2 sends raw Q14 xyzw and accuracy.
 * Standalone bench only. No HAL, interrupts, motor control or general SH-2 stack. */
#include <stdint.h>
#define REG(a) (*(volatile uint32_t *)(a))
#define BIT(n) (1u << (n))
#define A 0x46000000u
#define B 0x46000400u
#define C 0x46000800u
#define RCC 0x44020c00u
#define UART 0x40004400u
#define VAL REG(0xe000e018u)
#ifndef SCL_PORT
#define SCL_PORT A
#define SCL_PIN 15
#endif
#define MASK 0xffffffu
static void wait_us(unsigned us) {
    unsigned start = VAL;
    while (((start - VAL) & MASK) < us * 64u) {}
}
static void ms(unsigned n) { while (n--) wait_us(1000); }
static void mode(unsigned port, unsigned pin, unsigned value) {
    unsigned shift = pin * 2;
    REG(port) = (REG(port) & ~(3u << shift)) | (value << shift);
}
static void set(unsigned port, unsigned pin, int high) {
    REG(port+0x18) = BIT(pin + (high ? 0 : 16));
}
static int input(unsigned port, unsigned pin) {
    return !!(REG(port+0x10) & BIT(pin));
}
static void drain(unsigned port, unsigned pin) {
    set(port,pin,1);
    REG(port+4) |= BIT(pin);
    mode(port,pin,1);
}
static void send(char c) {
    while (!(REG(UART+0x1c) & BIT(7))) {}
    REG(UART+0x28) = c;
}
static void puts_serial(const char *s) { while (*s) send(*s++); }
static void number(int n) {
    if (n < 0) { send('-'); n = -n; }
    if (n >= 10) number(n/10);
    send('0'+n%10);
}
static void sda(int v) { set(B,9,v); }
static void scl(int v) { set(SCL_PORT,SCL_PIN,v); }
static int high(void) {
    scl(1);
    unsigned t = VAL;
    while (!input(SCL_PORT,SCL_PIN))
        if (((t-VAL)&MASK) > 640000) return 0;
    wait_us(5);
    return 1;
}
/* One full clock, including slave stretching. A released SDA reads a bit. */
static int bit(int v) {
    sda(v); wait_us(5);
    if (!high()) return -1;
    int b = input(B,9);
    scl(0); wait_us(1);
    return b;
}
static int write8(unsigned v) {
    for (int i=7;i>=0;i--) if (bit(v & BIT(i)) < 0) return 0;
    return bit(1)==0;
}
static int transfer(unsigned address, int read, uint8_t *p, unsigned n) {
    sda(1); wait_us(5);
    if (!high() || !input(B,9)) return 0;
    sda(0); wait_us(5); scl(0); wait_us(2);
    int ok = write8(address*2 + read);
    for (unsigned i=0;ok && i<n;i++) {
        if (!read) { ok = write8(p[i]); continue; }
        unsigned v=0;
        for (int j=0;j<8;j++) {
            int b=bit(1);
            if (b<0) { ok=0; break; }
            v=2*v+b;
        }
        p[i]=v;
        if (ok && bit(i+1==n)<0) ok=0;
    }
    sda(0); wait_us(5);
    if (!high()) ok=0;
    sda(1); wait_us(6);
    return ok;
}
#include "reports.h"
void reset(void) {
    REG(RCC+0x94) |= BIT(9)|BIT(10)|BIT(11);
    REG(RCC+0x9c) |= BIT(17);
    (void)REG(RCC+0x9c);
    REG(0xe000e014u)=MASK; VAL=0; REG(0xe000e010u)=5;
    REG(A+0x20)=(REG(A+0x20)&~0xf00u)|(7u<<8);
    mode(A,2,2);
    REG(UART+12)=556; REG(UART)=9;
    drain(SCL_PORT,SCL_PIN); drain(B,9);
    mode(C,7,0); REG(C+12)=(REG(C+12)&~(3u<<14))|BIT(14);
    drain(C,6);
    uint8_t p[1024];
    /* Set Feature, Game Rotation Vector, 20,000 microseconds. */
    uint8_t cmd[21]={21,0,2,0,0xfd,8,0,0,0,0x20,0x4e};
    for (unsigned attempt=0;;attempt++) {
        unsigned addr=(attempt&1)?0x4a:0x4b;
        puts_serial(addr==0x4b?"# probing 0x4B\n":"# probing 0x4A\n");
        set(C,6,0); ms(20); set(C,6,1); ms(150);
        for (int i=0;i<30;i++) {
            if (!input(C,7) && packet(addr,p)<0) break;
            ms(3);
        }
        if (!transfer(addr,0,cmd,sizeof cmd)) {
            puts_serial("# I2C failed: check 3V3, GND, SCL, SDA and reset\n");
            ms(1000); continue;
        }
        puts_serial("# feature sent, waiting for INT\n");
        unsigned idle=0;
        while (idle++<1500) {
            if (!input(C,7)) {
                int n=packet(addr,p);
                if (n<0) { puts_serial("# SHTP read error\n"); break; }
                if (reports(p,n)) idle=0;
            }
            ms(1);
        }
        puts_serial("# no stream, retrying\n");
    }
}
__attribute__((section(".vectors"),used))
const uintptr_t vectors[16]={0x2001c000u,(uintptr_t)reset};
