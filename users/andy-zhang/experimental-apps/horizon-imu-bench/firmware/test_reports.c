/* Native decoder regression. Run gcc firmware/test_reports.c -o build/test_reports
 * then build/test_reports. Checks single-read lengths for a captured Q14 report.
 * Output is pass/fail only. No GPIO, real time or electrical validation. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uint8_t frame[]={21,0,3,0x60,0xfb,0x15,0,0,0,8,0x30,3,0,0xd2,0xfe,0xe9,0xfe,5,0,0xfb,0x3f};
static char output[128];
static void puts_serial(const char *s){strcat(output,s);}
static void send(char c){char s[2]={c,0};puts_serial(s);}
static void number(int n){sprintf(output+strlen(output),"%d",n);}
#include "reports.h"
int main(void) {
    int n=read_size(frame);
    assert(n==21 && reports(frame,n)==1);
    assert(strcmp(output,"Q,48,-302,-279,5,16379,3\n")==0);
    assert(reports(frame,n-1)==0);
    frame[1]=128;
    assert(read_size(frame)==21 && reports(frame,n)==0);
    frame[1]=0; frame[2]=2;
    assert(reports(frame,n)==0);
    frame[0]=0; assert(read_size(frame)==4);
    frame[1]=4; assert(read_size(frame)==1024);
    frame[0]=1; assert(read_size(frame)==4);
    puts("PASS: single-read length bounds, signed Q14, truncation, continuation and channel mismatch");
}
