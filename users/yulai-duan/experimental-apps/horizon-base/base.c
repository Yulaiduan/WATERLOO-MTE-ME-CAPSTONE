/* Host and Cortex-M33 controller experiment. Compile with tests.py or arm_check.sh.
 * Pure numeric operations. Only the simulation consumes valid target requests. */
#include "base.h"
#include "gain.h"
#include <math.h>
_Static_assert(sizeof(Goal)==36 && sizeof(Sample)==112 && sizeof(Core)==56 &&
               sizeof(Decision)==72,"Unexpected ABI. Verify host bridge.");

static int bounded(float a, float limit) {
    return isfinite(a) && fabsf(a) <= limit;
}
static float clip(float v, float limit) {
    return v > limit ? limit : (v < -limit ? -limit : v);
}

static int attitude(const float u[3], const float g[3], float x[6]) {
    float n=0;
    for (int j=0;j<3;j++) {
        if (!bounded(u[j],1.05f) || !bounded(g[j],32.f)) return 0;
        n+=u[j]*u[j];
    }
    if (fabsf(n-1.f)>.02f || u[2]<.5f) return 0;
    x[1]=atan2f(u[1],u[2]);
    x[2]=atan2f(u[0],hypotf(u[1],u[2]));
    x[4]=g[0];
    x[5]=-g[1];
    return 1;
}
static void lqr(const float x[6], float delta[4]) {
    for (int i=0;i<4;i++) {
        float u=0.f;
        for (int j=0;j<6;j++) u-=K[i][j]*x[j];
        delta[i]=clip(u,.06981317008f); /* +/-4 degrees, same test range as MPC */
    }
}
int hz_tilt_only(const float up[3], const float gyro[3], float delta[4]) {
    float x[6]={0};
    for (int j=0;j<4;j++) delta[j]=0;
    if (!attitude(up,gyro,x)) return 0;
    lqr(x,delta);
    return 1;
}

void hz_reset(Core *s, uint32_t boot) {
    *s=(Core){.boot=boot};
}
static void inhibit(Core *s, Decision *d, uint32_t why) {
    s->mode=LOCKED;
    s->reason=why;
    s->forward=s->yaw=s->height=0;
    s->fresh=0;
    *d=(Decision){.mode=LOCKED,.reason=why};
}
static int neutral(const Goal *g) {
    return g->forward==0 && g->yaw==0 && g->height==0;
}
static int valid(const Goal *g, const Core *s, uint32_t now) {
    /* echo_us is the original local timestamp echoed from a status record.
     * Never compare the Jetson's absolute monotonic clock to the MCU's. */
    return s->boot && g->boot==s->boot && g->model==MODEL &&
           now-g->echo_us<=35000u && bounded(g->forward,.55f) &&
           bounded(g->yaw,.8f) && bounded(g->height,.004f);
}

void hz_step(Core *s, const Sample *a, const Goal *g, Decision *d) {
    *d=(Decision){0};
    uint32_t elapsed=a->now-s->last;
    int cadence=!s->seen || (elapsed>=4000u && elapsed<=6000u);
    int new_imu=!s->seen || a->imu_id==s->imu_id+1u;
    int new_enc=!s->seen || a->encoder_id==s->encoder_id+1u;
    s->last=a->now;
    s->seen=1;
    s->imu_id=a->imu_id;
    s->encoder_id=a->encoder_id;
    if (a->stop) { inhibit(s,d,STOPPED); return; }
    if (a->fault) { inhibit(s,d,DRIVE_FAULT); return; }
    if (!cadence) { inhibit(s,d,BAD_CYCLE); return; }
    if (a->imu_ok!=1 || !new_imu || a->now-a->imu_time>2000u ||
        !attitude(a->up,a->gyro,d->x)) { inhibit(s,d,BAD_IMU); return; }
    if (a->encoders_ok!=1 || !new_enc || a->now-a->encoder_time>5000u) {
        inhibit(s,d,BAD_ENCODER); return;
    }
    if (a->supported!=1) { inhibit(s,d,NO_SUPPORT); return; }
    for (int i=0;i<4;i++) {
        if (!isfinite(a->q[i]) || a->q[i]<2.09439f || a->q[i]>3.14160f ||
            !bounded(a->dq[i],32.f) || !bounded(a->wheels[i],8.f)) {
            inhibit(s,d,BAD_ENCODER); return;
        }
        d->x[0]-=.25f*J_RISE*(a->q[i]-RIDE);
        d->x[3]-=.25f*J_RISE*a->dq[i];
    }
    if (s->fresh<2) s->fresh++;
    if ((s->mode==RUN || s->mode==READY) && a->now-s->accepted>=LEASE_US) {
        inhibit(s,d,LEASE_END); return;
    }
    if (g) {
        if (g->mode==RELEASE) { inhibit(s,d,RELEASED); return; }
        int start=(s->mode==IDLE || s->mode==LOCKED) && s->fresh>=2 &&
                  g->mode==OPEN && g->session>s->session && g->sequence==1u && neutral(g);
        int update=(s->mode==READY || s->mode==RUN) && g->mode==HOLD_TO_RUN &&
                   g->session==s->session && g->sequence>s->sequence;
        if (!valid(g,s,a->now) || !(start || update)) {
            inhibit(s,d,BAD_GOAL); return;
        }
        s->session=g->session;
        s->sequence=g->sequence;
        s->accepted=a->now;
        s->mode=start ? READY : RUN;
        s->reason=OK;
        s->forward=g->forward;
        s->yaw=g->yaw;
        s->height=g->height;
        d->accepted=1;
    }
    d->mode=s->mode;
    d->reason=s->reason;
    if (s->mode!=RUN) return;
    /* Small offsets around the nominal 150 degree ride pose. */
    d->x[0]-=s->height;
    float du[4];
    lqr(d->x,du);
    /* Simple rolling approximation. Limiting both sides by one factor preserves curvature. */
    float half=.319f*s->yaw, peak=fabsf(s->forward)+fabsf(half);
    float scale=peak>.55f ? .55f/peak : 1.f;
    for (int i=0;i<4;i++) {
        d->hip[i]=RIDE+clip(du[i]-s->height/J_RISE,.06981317008f);
        d->wheel[i]=(s->forward+((i&1) ? half : -half))*scale;
        if (!isfinite(d->hip[i]) || !isfinite(d->wheel[i])) {
            inhibit(s,d,BAD_STATE); return;
        }
    }
    d->valid=1;
}
