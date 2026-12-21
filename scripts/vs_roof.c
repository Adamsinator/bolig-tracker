// Villaskitse: tilpas tagflader til overflademodellen (DHM/Overflade).
// Model pr. rektangel: h = r - s*max(|b-b0|, valm), rygning langs a. s=0 er fladt tag.
#include <math.h>
#include <string.h>
#include <stdlib.h>
typedef struct {float a0,a1,b0,b1; int ax; float c,r,s; int hip; float cost; int n;} R;
#define CLIP 1.0f
#define MAXN 4000
static float A[MAXN],B[MAXN],H[MAXN]; static int N;
static int cmpf(const void*x,const void*y){float d=*(float*)x-*(float*)y;return d<0?-1:d>0;}
// robust lineær tilpasning h = r - s*t; returnerer sum af klippede afvigelser
static float lin(const float*t,const float*h,int n,float r0,float*ro,float*so,int it,int flat){
  float r=r0,s=0,best=1e30f;
  for(int k=0;k<=it;k++){double w=0,wt=0,wh=0,wtt=0,wth=0;float c=0;
    for(int i=0;i<n;i++){float e=fabsf(h[i]-(r-s*t[i]));c+=e<CLIP?e:CLIP;float q=k==0?2.5f:1.0f,u=e/q,ww=1.f/(1.f+u*u);ww*=ww;w+=ww;wt+=ww*t[i];wh+=ww*h[i];wtt+=ww*t[i]*t[i];wth+=ww*t[i]*h[i];}
    if(k>0&&c<best){best=c;*ro=r;*so=s;}
    if(k==it)break;
    double D=w*wtt-wt*wt;if(w<1e-6)break;
    if(flat||D<1e-6){s=0;r=wh/w;}else{double b=(w*wth-wt*wh)/D;s=-b;if(s<0)s=0;if(s>1.75f)s=1.75f;r=(wh+s*wt)/w;}
  }
  return best;}
static void fit(R*q,int fine){
  static float a[MAXN],b[MAXN],h[MAXN],t[MAXN],srt[MAXN];int n=0;
  for(int i=0;i<N;i++)if(A[i]>=q->a0&&A[i]<q->a1&&B[i]>=q->b0&&B[i]<q->b1){a[n]=A[i];b[n]=B[i];h[n]=H[i];n++;}
  q->n=n;q->cost=1e30f;q->hip=0;q->s=0;q->r=0;q->c=0;q->ax=0;if(n<5){q->cost=n*CLIP;return;}
  memcpy(srt,h,n*sizeof(float));qsort(srt,n,4,cmpf);float med=srt[n/2],hi=srt[(int)(n*.85)];
  float r,s;memset(t,0,n*4);q->cost=lin(t,h,n,med,&r,&s,4,1)*1.0f;q->r=r;
  for(int ax=0;ax<2;ax++){float lo=ax?q->a0:q->b0,W=(ax?q->a1:q->b1)-lo,e0=ax?q->b0:q->a0,e1=ax?q->b1:q->a1;if(W<2.5f)continue;const float*p=ax?a:b,*l=ax?b:a;
    int K=fine?16:8;float bc=1e30f,bC=0,bR=0,bS=0;
    for(int pass=0;pass<(fine?2:1);pass++){float c0=pass?bC-W/K:lo,st=pass?W/K/4:W/K;int m=pass?9:K+1;
      for(int k=0;k<m;k++){float c=c0+k*st;if(c<lo||c>lo+W+1e-3)continue;float d=fabsf(c-lo-W/2)/W; // midterrygning er normalen
        if(d>.3f&&d<.47f&&!pass)continue;
        for(int i=0;i<n;i++)t[i]=fabsf(p[i]-c);float C=lin(t,h,n,hi,&r,&s,3,0);C+=(.03f*d+(d>.4f?.03f:0))*n;if(C<bc){bc=C;bC=c;bR=r;bS=s;}}}
    int bh=0;if(fine&&bS>.25f&&e1-e0>4){float hb=W/2;for(int hp=1;hp<4;hp++){for(int i=0;i<n;i++){float d=fabsf(p[i]-bC);if(hp&1){float g=hb-(l[i]-e0);if(g>d)d=g;}if(hp&2){float g=hb-(e1-l[i]);if(g>d)d=g;}t[i]=d;}
        float C=lin(t,h,n,hi,&r,&s,3,0)+(.02f*((hp&1)+(hp>>1)))*n+(.03f*fabsf(bC-lo-W/2)/W)*n;if(C<bc){bc=C;bh=hp;bR=r;bS=s;}}}
    float L=e1-e0;bc+=.02f*n*(L<W*.6f?1:0);
    if(bS*W/2<.45f)continue; // reelt fladt
    if(bc<q->cost-.03f*n){q->cost=bc;q->ax=ax;q->c=bC;q->r=bR;q->s=bS;q->hip=bh;}}
}
// pts: a,b,h pr. punkt; in: startrektangler (a0,a1,b0,b1); jog: mulige snit i a hhv. b. ud: 10 tal pr. rektangel
int roof_fit(int n,const float*pa,const float*pb,const float*ph,int nr,const float*rin,float pen,int maxr,float*out,float*cost){
  N=n>MAXN?MAXN:n;memcpy(A,pa,N*4);memcpy(B,pb,N*4);memcpy(H,ph,N*4);R q[24];if(nr>16)nr=16;
  for(int i=0;i<nr;i++){q[i].a0=rin[i*4];q[i].a1=rin[i*4+1];q[i].b0=rin[i*4+2];q[i].b1=rin[i*4+3];fit(&q[i],1);}
  int done[24]={0};
  while(nr<maxr){int w=-1;float wc=pen*1.3f;for(int i=0;i<nr;i++)if(!done[i]&&q[i].cost>wc){wc=q[i].cost;w=i;}if(w<0)break;
    R o=q[w],b1,b2;float bst=o.cost-pen;int ok=0;
    for(int ax=0;ax<2;ax++){float lo=ax?o.b0:o.a0,hi=ax?o.b1:o.a1;for(float c=lo+3;c<=hi-3;c+=1){R x=o,y=o;if(ax){x.b1=c;y.b0=c;}else{x.a1=c;y.a0=c;}fit(&x,0);if(x.cost>=bst)continue;fit(&y,0);if(x.n<8||y.n<8)continue;if(x.cost+y.cost<bst){bst=x.cost+y.cost;b1=x;b2=y;ok=1;}}}
    if(!ok){done[w]=1;continue;}
    fit(&b1,1);fit(&b2,1);if(b1.cost+b2.cost>o.cost-pen){done[w]=1;continue;}
    q[w]=b1;q[nr]=b2;nr++;}
  float C=0;for(int i=0;i<nr;i++){C+=q[i].cost+pen;float*o=out+i*10;o[0]=q[i].a0;o[1]=q[i].a1;o[2]=q[i].b0;o[3]=q[i].b1;o[4]=q[i].ax;o[5]=q[i].c;o[6]=q[i].r;o[7]=q[i].s;o[8]=q[i].hip;o[9]=q[i].n?q[i].cost/q[i].n:9;}
  *cost=C;return nr;}
