import { Routes, Route } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import Dashboard from './pages/Dashboard.jsx';
import LiveParking from './pages/LiveParking.jsx';
import VehicleParking from './pages/VehicleParking.jsx';
import FindVehicle from './pages/FindVehicle.jsx';
import Booking from './pages/Booking.jsx';
import Activity from './pages/Activity.jsx';
import AllocateParking from './pages/AllocateParking.jsx';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="live" element={<LiveParking />} />
        <Route path="allocate" element={<AllocateParking />} />
        <Route path="park" element={<VehicleParking />} />
        <Route path="find" element={<FindVehicle />} />
        <Route path="booking" element={<Booking />} />
        <Route path="activity" element={<Activity />} />
      </Route>
    </Routes>
  );
}
