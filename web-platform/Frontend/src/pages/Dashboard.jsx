import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import SeekerDashboard from './SeekerDashboard';
import ProviderDashboard from './ProviderDashboard';
import PolicyMakerDashboard from './PolicyMakerDashboard';
import AdminDashboard from './AdminDashboard';

const Dashboard = () => {
  const { user, loading } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!loading && !user) {
      navigate('/login');
    }
  }, [user, loading, navigate]);

  if (loading) {
    return <div className="loading">Loading...</div>;
  }

  if (!user) {
    return null;
  }

  // Render dashboard based on user role
  const renderDashboard = () => {
    switch (user.role) {
      case 'seeker':
        return <SeekerDashboard />;
      case 'provider':
        return <ProviderDashboard />;
      case 'policy_maker':
        return <PolicyMakerDashboard />;
      case 'admin':
        return <AdminDashboard />;
      default:
        return <div>Unknown role</div>;
    }
  };

  return (
    <div className="dashboard-container">
      {renderDashboard()}
    </div>
  );
};

export default Dashboard;
