import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import platformLogo from '../assets/platform-logo.png';
import partnerLogo from '../assets/partner_logo (1).svg';
import { Loader2 } from 'lucide-react';

const Login = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await login(email, password);
      navigate('/dashboard');
    } catch (err) {
      let errorMsg = 'Login failed. Please check your credentials.';
      
      if (err.message) {
        errorMsg = err.message;
      } else if (err.response) {
        errorMsg = err.response.data?.detail || err.response.data?.message || errorMsg;
      }
      
      setError(errorMsg);
      console.error('Login error:', err);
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
            <p className="text-green-3 font-black text-[10px] uppercase tracking-[0.5em] mb-2">Welcome Back</p>
            <h2 className="text-3xl font-black text-oxford-blue tracking-tighter mb-2">Login to Your Account</h2>
            <p className="text-text-muted text-sm">Enter your credentials to continue</p>
          </div>

          {/* Login Card */}
          <div className="bg-white rounded-[2.5rem] p-8 border border-border-light shadow-sm">
            <form onSubmit={handleSubmit} className="space-y-6">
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
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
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
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  placeholder="Enter your password"
                  className="w-full px-6 py-4 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-4 bg-brand-green text-oxford-blue rounded-full font-black text-base hover:bg-[#00E682] disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2 shadow-md hover:shadow-lg active:scale-[0.98]"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    <span>Logging in...</span>
                  </>
                ) : (
                  'Login'
                )}
              </button>
            </form>

            <p className="text-center mt-6 text-text-muted text-sm">
              Don't have an account?{' '}
              <Link to="/register" className="text-brand-green font-bold hover:text-green-3 transition-colors">
                Register here
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Login;
