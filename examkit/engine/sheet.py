import cv2,numpy as np,json,sys
import os
K=1.115; E=os.environ['EXAM']; R=E+'/scan/'
meta=json.load(open(E+'/meta.json'))
n=int(sys.argv[1]); side=sys.argv[2]; out=sys.argv[3]; part=int(sys.argv[4]) if len(sys.argv)>4 else 0
keys=[k for k,v in meta.items() if v['n']==n and v['kind']!='P' and ((v['x0']<985)==(side=='L'))]
keys.sort(key=lambda k:meta[k]['y'])
half=(len(keys)+1)//2
keys=keys[:half] if part==1 else keys[half:] if part==2 else keys
O=cv2.imread(R+f'w{n}.png'); M=cv2.resize(cv2.imread(E+f'/m{n}.png'),(1980,2805))
rows=[]
x0=88 if side=='L' else 985; x1=985 if side=='L' else 1892
for k in keys:
    y=meta[k]['y']; ys=70+(y-70)*K
    o=O[int(y-19):int(y+19),x0:x1]; m=M[int(ys-19*K):int(ys+19*K),x0:x1]; m=cv2.resize(m,(o.shape[1],o.shape[0]))
    lab=np.full((o.shape[0]*2,46,3),255,np.uint8); cv2.putText(lab,k.split(':')[1],(1,20),0,.45,(0,0,255),1)
    rows.append(np.hstack([lab,np.vstack([m,o])])); rows.append(np.full((4,o.shape[1]+46,3),(0,160,0),np.uint8))
img=np.vstack(rows); cv2.imwrite(out,cv2.resize(img,None,fx=0.62,fy=0.62,interpolation=cv2.INTER_AREA))
print(len(keys), img.shape)
