"""Estimate apparent wave crest celerity from real Sentinel-2 multispectral time lags."""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from scipy.ndimage import gaussian_filter
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent
SIZE = 96
STEP = 96  # Separate water or land windows. No overlapping-window pseudoreplication.
PIXEL = 10.0
RED_DELAY = 1.005
GREEN_DELAY = 0.527
F = np.fft.fftfreq(SIZE)
KY, KX = np.meshgrid(F, F, indexing='ij')
K = np.hypot(KX, KY)
BAND = (K >= 0.028) & (K <= 0.15) & ((KX > 0) | ((KX == 0) & (KY > 0)))
HANN = np.outer(np.hanning(SIZE), np.hanning(SIZE))

def spectrum(field):
    return np.fft.fft2(HANN * (field - gaussian_filter(field, 11)))

def wave_mode(blue, red, green):
    fft_blue = spectrum(blue)
    cross_red = spectrum(red) * fft_blue.conj()
    cross_green = spectrum(green) * fft_blue.conj()
    power = abs(cross_red)
    peak = np.unravel_index(np.argmax(np.where(BAND, power, 0)), power.shape)
    e = np.array([KX[peak], KY[peak]]) / K[peak]
    projection = KX*e[0] + KY*e[1]
    mask = (BAND & (projection > .94 * K)
            & (K > K[peak]*.65) & (K < K[peak]*1.35))
    f = projection[mask]
    def fit(cross):
        weights = abs(cross[mask])
        phases = np.angle(cross[mask])
        # In F_later * conj(F_earlier), a displacement produces negative phase.
        dx = -sum(weights*phases*f)/(2*np.pi*sum(weights*f*f))
        residual = np.angle(np.exp(1j*(phases + 2*np.pi*f*dx)))
        rms = np.sqrt(np.average(residual**2, weights=weights))
        return dx, rms
    dr, er = fit(cross_red)
    dg, eg = fit(cross_green)
    return {'peak_wavelength_m': PIXEL/K[peak], 'peak_power_fraction': power[peak]/sum(power[BAND]),
            'red_shift_px':dr, 'green_shift_px':dg, 'red_phase_rms_rad':er,
            'green_phase_rms_rad':eg, 'normal_east':e[0], 'normal_north':-e[1]}

def land_registration(blue, later):
    # Fit the two-dimensional translation on many fixed terrestrial edges.
    zone = (K > .05) & (K < .38)
    cross = (spectrum(later) * spectrum(blue).conj())[zone]
    z = cross / np.maximum(abs(cross), 1e-20)**.35
    fx, fy = KX[zone], KY[zone]
    def loss(dx):
        phase = 2j*np.pi*(fx*dx[0]-fy*dx[1])
        return -np.real(np.sum(z*np.exp(phase)))/np.sum(abs(z))
    result = minimize(loss, [0.,0.], method='L-BFGS-B',bounds=[(-2,2),(-2,2)])
    if not result.success:
        raise RuntimeError(result.message)
    return result.x

def calibration_test():
    yy,xx=np.mgrid[:SIZE,:SIZE]
    kx, ky=6/SIZE, 4/SIZE
    q=np.hypot(kx,ky)
    def frame(displacement):
        return np.cos(2*np.pi*(kx*xx+ky*yy-q*displacement))
    m=wave_mode(frame(0),frame(1.25),frame(.6))
    assert abs(m['red_shift_px']-1.25)<.08
    assert abs(m['green_shift_px']-.6)<.08
    return {'input_red_projection_px':1.25,'retrieved_red_projection_px':m['red_shift_px'],
            'input_green_projection_px':.6,'retrieved_green_projection_px':m['green_shift_px']}

def summary_stats(values):
    a = np.asarray(values)
    return {k:float(v) for k,v in zip(('p10','median','p90'),np.percentile(a,[10,50,90]))}

def main():
    manifest = json.loads((ROOT/'source.json').read_text())
    tr = Transformer.from_crs(32629, 4326, always_xy=True)
    results, samples = [], []
    for sid in sorted({entry['item'] for entry in manifest}):
        entries = [entry for entry in manifest if entry['item']==sid]
        bands = {}
        for entry in entries:
            path=ROOT/entry['path']
            entry['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
            with rasterio.open(path) as d:
                assert d.crs.to_epsg()==32629 and d.res==(PIXEL,PIXEL)
                bands[entry['name']]=d.read(1)
                transform=d.transform
        local = []
        for y in range(0, bands['scl'].shape[0]-SIZE+1, STEP):
            for x in range(0, bands['scl'].shape[1]-SIZE+1, STEP):
                tile=np.s_[y:y+SIZE,x:x+SIZE]
                scl=bands['scl'][tile]
                if np.mean(scl==6)>=.97:
                    kind='water'
                elif np.mean((scl==4)|(scl==5))>=.97:
                    kind='land control'
                else:
                    continue
                lon,lat=tr.transform(*(transform*(x+SIZE/2,y+SIZE/2)))
                m=wave_mode(*(bands[k][tile].astype('float64') for k in ('blue','red','green')))
                if kind=='land control':
                    blue=bands['blue'][tile].astype('float64')
                    for color in ('red','green'):
                        v=land_registration(blue,bands[color][tile].astype('float64'))
                        m[color+'_land_east_px'],m[color+'_land_north_px']=v
                local.append(dict(item=sid,x=x,y=y,lon=lon,lat=lat,kind=kind,**m))
        land=[m for m in local if m['kind']=='land control']
        def registrations(b):
            return np.array([[m[b+'_land_east_px'],m[b+'_land_north_px']] for m in land])
        red_land,green_land=registrations('red'),registrations('green')
        red_offset,green_offset=np.median(red_land,axis=0),np.median(green_land,axis=0)
        for m in local:
            normal=np.array([m['normal_east'],m['normal_north']])
            m['red_m_s']=(m['red_shift_px']-normal@red_offset)*PIXEL/RED_DELAY
            m['green_m_s']=(m['green_shift_px']-normal@green_offset)*PIXEL/GREEN_DELAY
            m['red_direction_degrees_grid_north']=(np.degrees(np.arctan2(*normal))+ (180 if m['red_m_s']<0 else 0))%360
            m['pass'] = (m['kind']=='water' and m['peak_power_fraction']>=.025
                    and m['red_phase_rms_rad']<=.35 and m['green_phase_rms_rad']<=.35
                    and abs(m['red_m_s']-m['green_m_s'])<=3.0)
        accepted=[m for m in local if m['pass']]
        results.append(dict(item=sid,granule_time=entries[0]['datetime'],water_windows=sum(m['kind']=='water' for m in local),
            land_control_windows=len(land),accepted_water_windows=len(accepted),
            red_registration_offset_east_north_px=red_offset.tolist(),
            green_registration_offset_east_north_px=green_offset.tolist(),
            static_registration_norm_error_m_s=summary_stats(np.linalg.norm(red_land-red_offset,axis=1)*PIXEL/RED_DELAY),
            apparent_wave_estimator_on_land_abs_m_s=summary_stats([abs(m['red_m_s']) for m in land]),
            apparent_crest_speed_m_s=summary_stats([abs(m['red_m_s']) for m in accepted]),
            wavelength_m=summary_stats([m['peak_wavelength_m'] for m in accepted]),
            cross_band_abs_disagreement_m_s=summary_stats([abs(m['red_m_s']-m['green_m_s']) for m in accepted])))
        samples.extend(local)
    with (ROOT/'windows.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for m in samples for k in m)));w.writeheader();w.writerows(samples)
    summary={'location':'Nazaré, Portugal','date':'2025-03-29','pixel_m':PIXEL,'window_m':SIZE*PIXEL,
        'elapsed_s_from_B02':{'B03':GREEN_DELAY,'B04':RED_DELAY},
        'source_timing':'https://documentation.marine.copernicus.eu/QUID/CMEMS-GLO-QUID-SDB-016-001.pdf',
        'algorithm_unit_test':calibration_test(),
        'method':'Separate within-granule acquisitions. Dominant Fourier mode in nonoverlapping 960 m windows, time-lagged spectral phase and static-land registration adjustment. P10/P90 span observed windows, not confidence limits.',
        'target':'Apparent celerity of the dominant surface wave pattern, perpendicular to crests. Bulk water current, depth and discharge cannot be determined from this output.',
        'validation':'Third-band internal agreement, static-land controls and an independent second overpass. No collocated buoy or instrument validation of speed.',
        'license':'Contains modified Copernicus Sentinel data 2025. Crops from Element 84 Earth Search L2A COGs; see URL and SHA256 per original band crop in source.json.',
        'scenes':results}
    (ROOT/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    (ROOT/'source.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    print(json.dumps(results, indent=2))
if __name__=='__main__':
    main()
