"""Local SFace reference matching. Scores are similarities, not probabilities."""
import numpy as np
from cluster import IGNORE, MARGIN

LIMIT=.60

def appearance(image,box):
    # Small colour summaries only. No raw body crops or biometric prediction.
    x,y,w,h=box
    areas=[(x+.1*w,y-.22*h,x+.9*w,y+.1*h),
           (x-.08*w,y+1.25*h,x+1.08*w,y+1.85*h)]
    out=[]
    for l,t,r,b in areas:
        if l<0 or t<0 or r>image.width or b>image.height:return []
        out.extend(image.crop(tuple(map(int,(l,t,r,b)))).convert('RGB').resize((1,1)).getpixel((0,0)))
    return out

def assess(faces,ignored,private):
    refs=[f for f in faces if f['label'] and (f['usable'] or f['photo']<0)]
    vectors=np.asarray([f['vector'] for f in refs])
    by_photo={}
    for i,ref in enumerate(refs):by_photo.setdefault(ref['photo'],[]).append(i)
    blocked=np.asarray(ignored)
    for f in faces:
        if f['label'] or not f['usable']:continue
        if len(blocked) and (blocked@f['vector']).max()>=IGNORE:continue
        scores={}
        if refs:
            similarities=vectors@f['vector']
            # Only inspect candidates close enough to affect the winner or margin.
            similarities[[i for i in by_photo.get(f['photo'],())]]=-1
            floor=max(0.,float(similarities.max())-.12)
            for i in np.flatnonzero(similarities>=floor):
                s=similarities[i]
                ref=refs[i]
                label=ref['label']
                # Only a minor supporting signal on the same day, never a match by itself.
                if (s>=.55 and ref.get('manual') and f.get('day') and f['day']==ref.get('day')
                        and f.get('look') and ref.get('look')
                        and max(abs(x-y) for x,y in zip(f['look'],ref['look']))<=18):
                    s=min(1.,float(s)+.05)
                scores[label]=max(scores.get(label,0),float(s))
        ranking=sorted(scores.items(),key=lambda x:-x[1])
        label,best=ranking[0] if ranking else ('',0.)
        second=ranking[1][1] if len(ranking)>1 else 0
        if best>=LIMIT and best-second>=MARGIN:
            f['candidate']=(best,label)
        elif best<LIMIT and label not in private:
            f['review']=min(59,int(best*100+.00001))
    taken={(f['photo'],f['label']) for f in faces if f['label']}
    for f in sorted((f for f in faces if 'candidate' in f),key=lambda f:-f['candidate'][0]):
        pair=(f['photo'],f['candidate'][1])
        if pair not in taken:
            f['label']=pair[1]
            taken.add(pair)
