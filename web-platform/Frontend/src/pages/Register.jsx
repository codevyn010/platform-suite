import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import platformLogo from '../assets/platform-logo.png';
import partnerLogo from '../assets/partner_logo (1).svg';
import { Loader2 } from 'lucide-react';

const Register = () => {
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    full_name: '',
    role: 'seeker',
    phone: '',
    city: '',
    province: '',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { register } = useAuth();
  const navigate = useNavigate();

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await register(formData);
      navigate('/dashboard');
    } catch (err) {
      const errorMsg = err.message || 'Registration failed. Please try again.';
      setError(errorMsg);
      console.error('Registration error:', err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-brand-gray font-sans">
      <div className="flex items-center justify-center min-h-screen px-4 py-12">
        <div className="w-full max-w-md">
          {/* Logos */}
          <div className="text-center mb-8">
            <div className="flex items-center justify-center gap-6 mb-6">
              <img 
                src={platformLogo} 
                alt="Platform Logo" 
                className="h-10 w-auto" 
              />
              <img 
                src={partnerLogo} 
                alt="Partner Logo" 
                className="h-12 w-auto" 
              />
            </div>
            <p className="text-green-3 font-black text-[10px] uppercase tracking-[0.5em] mb-2">Get Started</p>
            <h2 className="text-3xl font-black text-oxford-blue tracking-tighter mb-2">Create Your Account</h2>
            <p className="text-text-muted text-sm">Join the opportunity platform today</p>
          </div>

          {/* Register Card */}
          <div className="bg-white rounded-[2.5rem] p-8 border border-border-light shadow-sm">
            <form onSubmit={handleSubmit} className="space-y-5">
              {error && (
                <div className="bg-red-50 border border-red-200 text-red-600 px-4 py-3 rounded-[1.5rem] text-sm font-bold">
                  {error}
                </div>
              )}
              
              <div>
                <label htmlFor="email" className="block text-sm font-bold text-oxford-blue mb-2">
                  Email
                </label>
                <input
                  type="email"
                  id="email"
                  name="email"
                  value={formData.email}
                  onChange={handleChange}
                  required
                  placeholder="Enter your email"
                  className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                />
              </div>

              <div>
                <label htmlFor="password" className="block text-sm font-bold text-oxford-blue mb-2">
                  Password
                </label>
                <input
                  type="password"
                  id="password"
                  name="password"
                  value={formData.password}
                  onChange={handleChange}
                  required
                  placeholder="Enter your password"
                  minLength="6"
                  className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                />
              </div>

              <div>
                <label htmlFor="full_name" className="block text-sm font-bold text-oxford-blue mb-2">
                  Full Name
                </label>
                <input
                  type="text"
                  id="full_name"
                  name="full_name"
                  value={formData.full_name}
                  onChange={handleChange}
                  required
                  placeholder="Enter your full name"
                  className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                />
              </div>

              <div>
                <label htmlFor="role" className="block text-sm font-bold text-oxford-blue mb-2">
                  Role
                </label>
                <select
                  id="role"
                  name="role"
                  value={formData.role}
                  onChange={handleChange}
                  required
                  className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                >
                  <option value="seeker">Job Seeker</option>
                  <option value="provider">Job Provider</option>
                  <option value="policy_maker">Policy Maker</option>
                </select>
              </div>

              <div>
                <label htmlFor="phone" className="block text-sm font-bold text-oxford-blue mb-2">
                  Phone <span className="text-text-muted font-normal">(Optional)</span>
                </label>
                <input
                  type="tel"
                  id="phone"
                  name="phone"
                  value={formData.phone}
                  onChange={handleChange}
                  placeholder="Enter your phone number"
                  className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                />
              </div>

              <div>
                <label className="block text-sm font-bold text-oxford-blue mb-2">
                  Location
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <input
                    type="text"
                    name="city"
                    value={formData.city}
                    onChange={handleChange}
                    required
                    placeholder="City"
                    className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                  />
                  <input
                    type="text"
                    name="province"
                    value={formData.province}
                    onChange={handleChange}
                    required
                    placeholder="Province / Region"
                    className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-4 bg-brand-green text-oxford-blue rounded-full font-black text-base hover:bg-[#00E682] disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2 shadow-md hover:shadow-lg active:scale-[0.98] mt-2"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    <span>Registering...</span>
                  </>
                ) : (
                  'Register'
                )}
              </button>
            </form>

            <p className="text-center mt-6 text-text-muted text-sm">
              Already have an account?{' '}
              <Link to="/login" className="text-brand-green font-bold hover:text-green-3 transition-colors">
                Login here
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Register;
