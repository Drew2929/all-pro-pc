#include <stdint.h>
#include <stddef.h>
#include <string.h>
long h7a(const uint8_t*d,long n,uint8_t*o,long m,int sh){long s=0,t=0;int dm=(1<<sh)-1;while(s<n&&t<m){int k=d[s++];for(int i=0;i<8&&t<m;i++,k>>=1){if(k&1){if(s+2>n)return -1;int w=d[s]<<8|d[s+1];s+=2;int x=w&dm;long l=(w>>sh)+3;if(!x||x>t||t+l>m)return -2;while(l--){o[t]=o[t-x];t++;}}else{if(s>=n)return -3;o[t++]=d[s++];}}}return t==m?0:-4;}
uint64_t fnv8(const uint8_t*d,long n){uint64_t h=0xcbf29ce484222325ull;long i=0;for(;i+8<=n;i+=8){uint64_t v;memcpy(&v,d+i,8);h^=v;h*=0x100000001b3ull;}for(;i<n;i++){h^=d[i];h*=0x100000001b3ull;}return h;}
#define U(p) ((uint32_t)(p)[0]<<24|(p)[1]<<16|(p)[2]<<8|(p)[3])
long heads(const uint8_t*b,long n,uint32_t*out,long mx){long c=0;for(long p=0;p+0xe0<=n&&c<mx;p+=4){uint32_t f0=U(b+p+0x94);if((f0&3)!=2)continue;uint32_t f2=U(b+p+0x9c);uint32_t w=(f2&0x1fff)+1,h=((f2>>13)&0x1fff)+1;if(U(b+p+0x60)!=(w<<16|h))continue;uint32_t sz=U(b+p+0x70);if(!sz||sz>0x4000000)continue;out[c++]=p;}return c;}
