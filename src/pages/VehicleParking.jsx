import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Camera, CircleCheck, MapPin, LogOut, AlertCircle, RefreshCw, X } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { VEHICLE_TYPES, ZONES } from '../data/mockData';
import { formatPlate, normalizePlate } from '../utils';
import PageHeader from '../components/PageHeader';
import { QRCodeSVG } from 'qrcode.react';
import { demoFetch } from '../api';

function ParkingSuccess({ number, type, slotId, zoneId, floor, onLeave, leaving, leaveError }) {
  const zone = ZONES.find((item) => item.id === zoneId);
  return (
    <>
      <PageHeader title="Vehicle parking" subtitle="Your vehicle is parked" />
      <div className="card max-w-xl p-6">
        <div className="mb-4 flex items-center gap-2 text-emerald-300"><CircleCheck size={20} /> Parked successfully</div>
        <p className="text-sm text-slate-400">{formatPlate(number)} · {type}</p>
        <p className="mt-2 text-5xl font-bold text-cyan-300">{slotId}</p>
        <p className="mt-1 text-sm text-slate-300">{zone?.name || `Zone ${zoneId}`} · {floor || zone?.label || 'Floor not configured'}</p>
        <div className="mt-6 flex flex-wrap gap-2">
          <Link to={`/find?vehicle=${encodeURIComponent(number)}`} className="btn-primary"><MapPin size={16} /> Find My Vehicle</Link>
          <button type="button" onClick={onLeave} disabled={leaving} className="btn-ghost disabled:opacity-50"><LogOut size={16} /> {leaving ? 'Updating…' : "I'm Leaving"}</button>
        </div>
        {leaveError && <p role="alert" className="mt-4 text-sm text-red-300">{leaveError}</p>}
      </div>
    </>
  );
}

const apiVehicleType = (type) => ({ car: 'car', suv: 'car', bike: 'motorcycle', motorcycle: 'motorcycle', van: 'van', ev: 'car', truck: 'truck', bus: 'bus' }[String(type).toLowerCase()] || 'other');

export default function VehicleParking() {
  const { selectedId, myVehicle, activeAllocation, parkVehicle, leaveSlot, leaveAllocation } = useParking();
  const navigate = useNavigate();
  const [number, setNumber] = useState('');
  const [type, setType] = useState('Car');
  const [cameraOpen, setCameraOpen] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [scanMessage, setScanMessage] = useState('');
  const [leaving, setLeaving] = useState(false);
  const [leaveError, setLeaveError] = useState('');
  const [entrySession, setEntrySession] = useState(null);
  const [entryBusy, setEntryBusy] = useState(false);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const valid = normalizePlate(number).length >= 6;

  const stopCamera = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraOpen(false);
  };

  const startCamera = async () => {
    setScanMessage('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } }, audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
    } catch {
      setScanMessage('Camera access failed. Allow camera permission or enter the number manually.');
    }
  };

  useEffect(() => {
    if (cameraOpen && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      videoRef.current.play().catch(() => setScanMessage('Could not start the camera preview.'));
    }
  }, [cameraOpen]);

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  const captureAndDetect = async () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) {
      setScanMessage('Camera is not ready yet. Please wait and try again.');
      return;
    }
    setScanning(true);
    setScanMessage('Reading number plate...');
    try {
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.95));
      if (!blob) throw new Error('Could not capture the camera image');
      const form = new FormData();
      form.append('file', blob, 'parking-camera.jpg');
      const response = await fetch('/api/v1/vehicles/detect-number-plate', { method: 'POST', body: form });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || data.error?.message || 'Recognition request failed');
      if (!data.success || !data.vehicle_number) {
        setScanMessage(data.message || 'Number plate not detected. Try again.');
        return;
      }
      setNumber(data.vehicle_number);
      const entry = await demoFetch('/entries', { method: 'POST', body: JSON.stringify({ registration_number: data.vehicle_number, confidence: data.confidence ?? 0.5, vehicle_type: apiVehicleType(type), camera_event_id: crypto.randomUUID() }) });
      setEntrySession(entry);
      setScanMessage(entry.status === 'awaiting_manual_confirmation' ? 'Low confidence. Confirm the detected number below to issue a Demo QR.' : 'Demo entry created. Scan the QR to assign your slot.');
      stopCamera();
    } catch (error) {
      setScanMessage(error.message || 'Could not connect to the recognition service.');
    } finally {
      setScanning(false);
    }
  };

  const createManualEntry = async (event) => {
    event.preventDefault();
    if (!valid) return;
    setEntryBusy(true); setScanMessage('');
    try {
      const entry = await demoFetch('/entries', { method: 'POST', body: JSON.stringify({ registration_number: normalizePlate(number), confidence: 1, manual_confirmation: true, vehicle_type: apiVehicleType(type), camera_event_id: crypto.randomUUID() }) });
      setEntrySession(entry);
      setScanMessage('Demo entry ready. Scan the QR code to assign the nearest available slot.');
    } catch (error) { setScanMessage(error.message || 'Could not create Demo entry.'); }
    finally { setEntryBusy(false); }
  };

  const confirmLowConfidence = async () => {
    if (!valid || !entrySession) return;
    setEntryBusy(true);
    try {
      const entry = await demoFetch(`/entries/${entrySession.session_id}/confirm`, { method: 'POST', body: JSON.stringify({ registration_number: normalizePlate(number), vehicle_type: apiVehicleType(type) }) });
      setEntrySession(entry);
      setScanMessage('Number confirmed. Scan the single-use Demo QR to assign your slot.');
    } catch (error) { setScanMessage(error.message || 'Could not confirm the vehicle number.'); }
    finally { setEntryBusy(false); }
  };

  const remoteParked = activeAllocation?.status === 'in_use' ? activeAllocation : null;
  if (myVehicle || remoteParked) {
    const parked = remoteParked || myVehicle;
    const slotId = remoteParked?.slot_id || myVehicle.slotId;
    const zoneId = remoteParked?.zone || myVehicle.slotId[0];
    const floor = remoteParked?.floor;
    const leave = async () => {
      setLeaving(true);
      setLeaveError('');
      try {
        if (remoteParked) {
          await leaveAllocation(remoteParked);
        } else {
          leaveSlot();
        }
        navigate('/live');
      } catch (error) {
        setLeaveError(error.message || 'Could not close the parking session. Please retry.');
      } finally {
        setLeaving(false);
      }
  };
    return (
      <ParkingSuccess number={remoteParked?.registration_number || parked.number}
        type={remoteParked?.vehicle_type || parked.type} slotId={slotId} zoneId={zoneId}
        floor={floor} onLeave={leave} leaving={leaving} leaveError={leaveError} />
    );
  }

  if (activeAllocation) {
    const zone = ZONES.find((z) => z.id === activeAllocation.zone);
    return (
      <>
        <PageHeader title="Vehicle parking" subtitle="Your demo parking reservation is ready" />
        <div className="card max-w-xl p-6">
          <div className="mb-4 flex items-center gap-2 text-emerald-300"><CircleCheck size={20} /> Slot assigned</div>
          <p className="text-sm text-slate-400">{formatPlate(activeAllocation.registration_number)} · {activeAllocation.vehicle_type}</p>
          <p className="mt-2 text-5xl font-bold text-cyan-300">{activeAllocation.slot_id}</p>
          <p className="mt-1 text-sm text-slate-300">{zone?.name || `Zone ${activeAllocation.zone}`} · {activeAllocation.floor || zone?.label || 'Floor not configured'}</p>
          <p className="mt-4 text-sm text-slate-400">Your vehicle details are already saved with this reservation.</p>
          <Link to={`/live?slot=${encodeURIComponent(activeAllocation.slot_id)}`} state={{ allocation: activeAllocation }} className="btn-primary mt-6"><MapPin size={16} /> View route in Demo Parking</Link>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Vehicle parking" subtitle="Detect your number plate or enter it manually, then confirm your slot" />
      <form className="card max-w-xl space-y-5 p-6"
        onSubmit={createManualEntry}>
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <label className="label" htmlFor="plate">Vehicle number</label>
            <span className="text-xs text-slate-400">Camera recognition</span>
          </div>
          {!cameraOpen ? (
            <button type="button" onClick={startCamera} className="btn-ghost w-full justify-center">
              <Camera size={17} /> Auto Detect Number Plate
            </button>
          ) : (
            <div className="space-y-3 rounded-xl border border-cyan-400/30 bg-slate-950/70 p-3">
              <video ref={videoRef} autoPlay muted playsInline className="max-h-64 w-full rounded-lg bg-black object-contain" />
              <div className="flex gap-2">
                <button type="button" onClick={captureAndDetect} disabled={scanning} className="btn-primary flex-1 justify-center disabled:opacity-50">
                  <Camera size={16} /> {scanning ? 'Scanning...' : 'Capture & Detect'}
                </button>
                <button type="button" onClick={stopCamera} className="btn-ghost" aria-label="Close camera"><X size={17} /></button>
              </div>
            </div>
          )}
          {scanMessage && <p role="status" className="text-sm text-cyan-200">{scanMessage}</p>}
          <div>
            <label className="label" htmlFor="plate-manual">Detected / manually entered number</label>
            <input id="plate-manual" className="input uppercase" placeholder="e.g. TN58AB1234" value={number}
              onChange={(e) => setNumber(e.target.value.toUpperCase().replace(/[^A-Z0-9 ]/g, ''))} autoComplete="off" />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="type">Vehicle type</label>
          <select id="type" className="input" value={type} onChange={(e) => setType(e.target.value)}>
            {VEHICLE_TYPES.map((t) => <option key={t}>{t}</option>)}
          </select>
        </div>
        {selectedId ? (
          <div className="rounded-xl border border-cyan-400/30 bg-cyan-400/10 p-4">
            <p className="text-xs text-slate-400">Selected slot</p>
            <p className="text-3xl font-bold text-cyan-300">{selectedId}</p>
          </div>
        ) : (
          <div className="flex items-start gap-3 rounded-xl border border-yellow-400/30 bg-yellow-400/10 p-4 text-sm text-yellow-200">
            <AlertCircle size={18} className="mt-0.5 shrink-0" />
            <span>No slot selected. <Link to="/live" className="underline">Pick an available slot</Link> first.</span>
          </div>
        )}
        <p className="text-xs text-slate-400">Please verify the OCR result. Camera recognition may be affected by lighting, angle and plate quality.</p>
        <button className="btn-primary w-full" disabled={!valid || entryBusy}>{entryBusy ? 'Creating Demo entry…' : 'Create Demo entry QR'}</button>
        {entrySession?.status === 'awaiting_manual_confirmation' && <button type="button" className="btn-ghost w-full" disabled={!valid || entryBusy} onClick={confirmLowConfidence}>Confirm detected registration number</button>}
        {entrySession?.qr_token && <div className="mt-4 rounded-xl border border-cyan-400/30 bg-slate-950/60 p-4 text-center">
          <p className="mb-3 text-sm font-semibold text-cyan-200">Demo entry QR · expires soon · one use</p>
          <QRCodeSVG value={`${window.location.origin}/allocate?entry_token=${encodeURIComponent(entrySession.qr_token)}`} size={208} level="M" className="mx-auto rounded bg-white p-2" />
          <p className="mt-3 break-all text-xs text-slate-400">Scan with your phone camera to open ParkVision and assign a slot. QR contains only an expiring token.</p>
        </div>}
      </form>
    </>
  );
}
