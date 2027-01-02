import { Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import Dashboard from './pages/Dashboard.jsx';
import LiveParking from './pages/LiveParking.jsx';
import Vehicles from './pages/Vehicles.jsx';
import VehicleParking from './pages/VehicleParking.jsx';
import FindVehicle from './pages/FindVehicle.jsx';
import FindSession from './pages/FindSession.jsx';
import Booking from './pages/Booking.jsx';
import Activity from './pages/Activity.jsx';
import AllocateParking from './pages/AllocateParking.jsx';
import Operator from './pages/Operator.jsx';
import { useParking } from './context/ParkingContext.jsx';
import CustomerSession from './pages/CustomerSession.jsx';

export default function App() {
  const { mode } = useParking();
  if (mode === null) return <p className="p-8 text-slate-400">Connecting…</p>;
  // The older park/booking screens are simulator screens, so they only exist in demo mode.
  const demoOnly = (page) => (mode === 'demo' ? page : <Navigate to="/find" replace />);
  return (
    <Routes>
      <Route path="/customer/session" element={<CustomerSession />} />
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="live" element={<LiveParking />} />
        <Route path="vehicles" element={<Vehicles />} />
        <Route path="find" element={mode === 'demo' ? <FindVehicle /> : <FindSession />} />
        <Route path="activity" element={<Activity />} />
        <Route path="operator" element={<Operator />} />
        <Route path="allocate" element={demoOnly(<AllocateParking />)} />
        <Route path="park" element={demoOnly(<VehicleParking />)} />
        <Route path="booking" element={demoOnly(<Booking />)} />
      </Route>
    </Routes>
  );
}
