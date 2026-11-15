"""WSI geometry and bounded viewport tile planning. No Qt or file access."""
from dataclasses import dataclass, field
import math
from uuid import uuid4

MAX_REDUCE = 4   # largest whole-factor reduction of a stored level in the worker


@dataclass(frozen=True)
class WsiSource:
    path: str
    dimensions: tuple
    level_dimensions: tuple
    downsamples: tuple
    analysis_size: tuple
    token: str = field(default_factory=lambda:uuid4().hex)

    @property
    def scale(self):
        # Anchor to the actual pixel grid read for the overview. Independent
        # full/level dimension ratios differ slightly due to pyramid rounding.
        for size,downsample in zip(self.level_dimensions,self.downsamples):
            if size == self.analysis_size:
                return downsample,downsample
        return tuple(full/analysis for full,analysis in zip(self.dimensions,self.analysis_size))

    def tiles(self,bounds,zoom,dpr=1.,tile_size=512,limit=64):
        """Return central tiles first, with one-pixel overlap to cover seams.

        Scene coordinates stay in analysis pixels. Tile read locations are
        integer level-0 pixels, as required by OpenSlide. No source reads here.
        Each request is (key, level-0 location, read size in level pixels, scene
        rect); key is (token, level, column, row, reduction factor).
        """
        density = zoom*dpr
        if not math.isfinite(density) or density <= 1.:
            return []  # the existing analysis image already supplies enough pixels
        sx,sy = self.scale
        desired = min(sx,sy)/density
        levels = [i for i,d in enumerate(self.downsamples) if d <= desired*(1+1e-6)]
        level = max(levels,key=lambda i:self.downsamples[i]) if levels else 0
        # Between stored levels, the worker box-reduces the finer level by a whole
        # factor, so a tile holds about one pixel per screen pixel: less to cache
        # and paint, and no aliasing from scaling it down while drawing.
        reduce = max(1,min(MAX_REDUCE,int(desired/self.downsamples[level]+1e-6)))
        left,top,right,bottom = bounds
        aw,ah = self.analysis_size
        left,top,right,bottom = max(0,left),max(0,top),min(aw,right),min(ah,bottom)
        if right <= left or bottom <= top:
            return []
        # Coarsen only if an unusually large viewport exceeds the item budget:
        # the next effective resolution, preferring the coarser stored level.
        chosen = self.downsamples[level]*reduce
        options = sorted((d*r,-i,i,r) for i,d in enumerate(self.downsamples)
                         for r in range(1,MAX_REDUCE+1) if d*r >= chosen*(1-1e-6))
        for effective,_,candidate,r in options:
            if effective >= min(sx,sy)*.99:
                return []  # overview is enough at this fallback resolution
            ds = self.downsamples[candidate]
            w,h = self.level_dimensions[candidate]
            ew,eh = -(-w//r),-(-h//r)   # the level's size after reducing
            x0,y0 = int(left*sx/effective)//tile_size,int(top*sy/effective)//tile_size
            x1 = min((ew-1)//tile_size,int(math.ceil(right*sx/effective)-1)//tile_size)
            y1 = min((eh-1)//tile_size,int(math.ceil(bottom*sy/effective)-1)//tile_size)
            if (x1-x0+1)*(y1-y0+1) > limit:
                continue
            requests = []
            for y in range(y0,y1+1):
                for x in range(x0,x1+1):
                    # Tile edges in reduced pixels; reads are in level pixels.
                    px,py = max(0,x*tile_size-1)*r,max(0,y*tile_size-1)*r
                    size = (min(w,((x+1)*tile_size+1)*r)-px,min(h,((y+1)*tile_size+1)*r)-py)
                    location = (math.floor(px*ds),math.floor(py*ds))
                    rect = (location[0]/sx,location[1]/sy,size[0]*ds/sx,size[1]*ds/sy)
                    key = (self.token,candidate,x,y,r)
                    requests.append((key,location,size,rect))
            cx,cy = (left+right)/2,(top+bottom)/2
            return sorted(requests,key=lambda r:(r[3][0]+r[3][2]/2-cx)**2+(r[3][1]+r[3][3]/2-cy)**2)
        return []
