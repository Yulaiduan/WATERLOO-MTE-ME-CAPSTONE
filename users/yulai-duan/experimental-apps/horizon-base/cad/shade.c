// Orthographic z-buffer for an offline view without OpenGL.
#include <math.h>
void draw(int w,int h,float* rgb,float* z,int count,float* v,int* f,float* color){
 for(int i=0;i<count;i++,f+=3){
  float *a=v+3*f[0], *b=v+3*f[1], *c=v+3*f[2];
  float ux=b[0]-a[0],uy=b[1]-a[1],uz=b[2]-a[2];
  float vx=c[0]-a[0],vy=c[1]-a[1],vz=c[2]-a[2];
  float nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
  if(fabsf(nz)<1.e-6)continue;
  float li=(-.38f*nx-.77f*ny+.50f*nz)*copysignf(1,nz)/sqrtf(nx*nx+ny*ny+nz*nz);
  float lum=.61f+.48f*fmaxf(li,0)+.16f*li, glint=30*powf(fmaxf(li,0),12);
  int x0=fmaxf(0,ceilf(fminf(a[0],fminf(b[0],c[0])))),x1=fminf(w-1,floorf(fmaxf(a[0],fmaxf(b[0],c[0]))));
  int y0=fmaxf(0,ceilf(fminf(a[1],fminf(b[1],c[1])))),y1=fminf(h-1,floorf(fmaxf(a[1],fmaxf(b[1],c[1]))));
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
   float r=((x-a[0])*vy-(y-a[1])*vx)/nz,s=((y-a[1])*ux-(x-a[0])*uy)/nz;
   if(r<0||s<0||r+s>1)continue;
   float dep=a[2]+uz*r+vz*s;
   int j=y*w+x;
   if(dep>z[j]){z[j]=dep;for(int k=0;k<3;k++)rgb[3*j+k]=lum*color[k]+glint;}
  }
 }
}
