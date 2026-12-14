import { ArrowRight, BatteryCharging, MapPin, PlugZap, Zap } from 'lucide-react';
import electricCar from './assets/opening-electric-car.webp';

export function EvHero({ initialPercent, arrivalPercent, stationCount, coreCount, openStations }) {
  const percent = arrivalPercent ?? initialPercent;

  return <section className="ev-hero" aria-labelledby="planner-title">
    <div className="ev-hero-copy">
      <span className="ev-region"><MapPin size={14} /> Ankara</span>
      <h1 id="planner-title">Elektrikli araç<br className="ev-heading-break" /> rota planlayıcı</h1>
      <p>Bataryanı ayarla, şarj duraklarını gör ve yolculuğunu planla.</p>
      <button className="ev-network-link" type="button" onClick={openStations}>
        <PlugZap size={17} /><span>{stationCount ? `${stationCount} istasyon kaydı` : 'Ankara şarj ağı'}</span><ArrowRight size={15} />
      </button>
      {coreCount > 0 && <small className="ev-core-count">Rota ağında {coreCount} şarj istasyonu</small>}
    </div>

    <div className="ev-showcase">
      <div className="ev-orbit ev-orbit-outer" aria-hidden="true" /><div className="ev-orbit ev-orbit-inner" aria-hidden="true" />
      <div className="ev-road-glow" aria-hidden="true" />
      <img className="ev-display-car" src={electricCar} width={480} height={240} alt="" />
      <div className="ev-display-zap" aria-hidden="true"><Zap size={20} fill="currentColor" /></div>
      <div className="ev-charge-meter">
        <span><BatteryCharging size={16} /> {arrivalPercent === undefined ? 'Başlangıç şarjı' : 'Tahmini varış şarjı'}</span>
        <strong>%{percent}</strong>
        <div className="ev-meter-track" style={{ '--ev-charge': `${percent}%` }} aria-hidden="true"><i /></div>
      </div>
    </div>
  </section>;
}
