import { ArrowDown, Clock3, Navigation, Zap } from 'lucide-react';

export function formatDuration(minutes) {
  const seconds = Math.round(minutes * 60);
  const units = [[Math.floor(seconds / 3600), 'sa'], [Math.floor(seconds / 60) % 60, 'dk'], [seconds % 60, 'sn']];
  return units.filter(([value]) => value > 0).map(([value, unit]) => `${value} ${unit}`).join(' ') || '0 dk';
}

function buildSteps(visits) {
  const steps = [];
  let distance = 0;
  let minutes = 0;
  let via = [];
  let chargeNumber = 0;

  for (const [index, visit] of visits.entries()) {
    distance += visit.leg_km ?? 0;
    minutes += visit.leg_minutes ?? 0;
    const origin = index === 0;
    const destination = index === visits.length - 1;
    const charging = visit.departure_percent > visit.arrival_percent;

    if (!origin && !destination && !charging) {
      via.push(visit.id);
      continue;
    }

    if (charging) chargeNumber += 1;
    steps.push({ visit, index, origin, destination, charging, chargeNumber, distance, minutes, via });
    distance = 0;
    minutes = 0;
    via = [];
  }

  return steps;
}

export default function Itinerary({ plan, points, formatNumber }) {
  const pointById = new Map(points.map(point => [point.id, point]));
  const steps = buildSteps(plan.visits);

  return <section className="card details-card itinerary-card" aria-labelledby="itinerary-heading">
    <header className="itinerary-heading">
      <div className="card-heading"><span className="square-icon"><Navigation size={19} /></span><h3 id="itinerary-heading">Yolculuk adımları</h3></div>
      <dl className="itinerary-totals">
        <div><dt>Tahmini sürüş</dt><dd>{formatDuration(plan.drive_minutes)}</dd></div>
        <div><dt>Tahmini şarj</dt><dd>{formatDuration(plan.charge_minutes)}</dd></div>
        <div className="itinerary-total"><dt>Tahmini toplam</dt><dd>{formatDuration(plan.drive_minutes + plan.charge_minutes)}</dd></div>
      </dl>
    </header>

    <ol className="itinerary" role="list">{steps.map(step => {
      const { visit, index, origin, destination, charging, chargeNumber, distance, minutes, via } = step;
      const point = pointById.get(visit.id);
      const stage = origin && !charging ? 'Başlangıç' : destination ? 'Varış' :
        `${origin ? 'Başlangıç · ' : ''}${chargeNumber}. şarj durağı`;
      return <li className="journey-step" key={`${index}-${visit.id}`}>
        {!origin && <div className="journey-leg">
          <ArrowDown size={16} aria-hidden="true" />
          <div>
            <p><strong>{formatNumber(distance)} km</strong><span aria-hidden="true">·</span>{formatDuration(minutes)} sürüş</p>
            {via.length > 0 && <details>
              <summary>{via.length} geçiş noktası</summary>
              <ul>{via.map((id, viaIndex) => <li key={`${viaIndex}-${id}`}>{pointById.get(id)?.name ?? 'Geçiş noktası'}</li>)}</ul>
            </details>}
          </div>
        </div>}

        <div className={`journey-stop${charging ? ' journey-stop-charge' : ''}`}>
          <span className="journey-marker" aria-hidden="true">{origin ? 'A' : destination ? 'B' : chargeNumber}</span>
          <div className="journey-stop-inner">
            <div className="journey-stop-heading">
              <div className="journey-location">
                <p>{stage}</p>
                <h4>{point?.name ?? 'Seçilen konum'}</h4>
                {point?.id.startsWith('pin:') && <small>{point.district}</small>}
              </div>
              {charging ? <div className="journey-wait"><Clock3 size={14} aria-hidden="true" /> Şarj için bekle <strong>{formatDuration(visit.charge_minutes)}</strong></div> :
                <p className="journey-endpoint-battery">{origin ? 'Başlangıç şarjı' : 'Tahmini varış şarjı'} <strong>%{visit.arrival_percent}</strong></p>}
            </div>
            {charging && <dl className="journey-charge-details">
              <div><dt>{origin ? 'Başlangıç şarjı' : 'Durağa varış'}</dt><dd>%{visit.arrival_percent}</dd></div>
              <div><dt>Yola devam</dt><dd>%{visit.departure_percent}</dd></div>
              <div className="journey-energy"><dt><Zap size={12} aria-hidden="true" /> Alınacak enerji</dt><dd>+{formatNumber(visit.charge_kwh)} kWh</dd></div>
            </dl>}
          </div>
        </div>
      </li>;
    })}</ol>
  </section>;
}
