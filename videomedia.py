"""Read local camera videos without re-encoding or modifying the source."""
from datetime import datetime
import re
import av

VIDEOS=set('.mp4 .mov .m4v .mts .m2ts .avi .mkv .webm .3gp .mpg .mpeg'.split())


def gps_text(lat,lon):
    def part(n):
        d=int(abs(n))
        minutes=(abs(n)-d)*60
        return f'({d}, {int(minutes)}, {(minutes-int(minutes))*60:.7f})'
    return f"{part(lat)} {'S' if lat<0 else 'N'} {part(lon)} {'W' if lon<0 else 'E'}"


def parse(tags):
    tags={k.lower():str(v).strip() for k,v in tags.items()}
    when=None
    for key in ('com.apple.quicktime.creationdate','creation_time','date','date_recorded','icrd'):
        try:
            when=datetime.fromisoformat(tags[key].replace('Z','+00:00')).replace(tzinfo=None)
            break
        except (KeyError,ValueError):
            pass
    gps=''
    for key in ('com.apple.quicktime.location.iso6709','location','location-eng','location_iso6709'):
        m=re.match(r'^([+-]\d{1,2}(?:\.\d+)?)([+-]\d{1,3}(?:\.\d+)?)(?=[+\-/ ]|$)',tags.get(key,''))
        if m:
            lat,lon=map(float,m.groups())
            if abs(lat)<=90 and abs(lon)<=180 and (lat or lon):
                gps=gps_text(lat,lon)
                break
    return when,gps


def read(path,poster=False):
    # File objects also support Windows UNC paths. Disallow secondary network inputs.
    with path.open('rb') as src,av.open(src,options={'protocol_whitelist':'pipe'}) as container:
        stream=next(s for s in container.streams.video if not s.disposition & av.stream.Disposition.attached_pic)
        if not poster:
            return parse({**stream.metadata,**container.metadata})
        if stream.duration and stream.time_base:
            try:
                container.seek(int(stream.duration*0.25),stream=stream,backward=True)
            except (ValueError,OSError):
                pass
        frame=next(container.decode(stream))
        image=frame.to_image()
        if frame.rotation:
            image=image.rotate(frame.rotation,expand=True)
        image.thumbnail((1280,900))
        return image
