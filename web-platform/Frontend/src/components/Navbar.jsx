import React from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { LogOut } from 'lucide-react';
import platformLogo from '../assets/platform-logo.png';
import partnerLogo from '../assets/partner_logo (1).svg'; 

const Navbar = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };
  return (
    <nav className="bg-white border-b border-border-light px-8 py-4 sticky top-0 z-50 shadow-sm">
      <div className="max-w-7xl mx-auto flex justify-between items-center">
        
        {/* Brand Lockup: Tightened Orange Dot on the 'i' */}
        <div className="flex items-center cursor-pointer group">
          <img 
            src={platformLogo} 
            alt="Platform Icon" 
            className="h-8 w-auto mr-4 transition-transform group-hover:scale-105" 
          />
          
          <div className="flex items-center gap-3">
            <span className="text-[22px] font-semibold lowercase tracking-tight text-oxford-blue">
              platform
            </span>

            <div className="h-6 w-[1px] bg-border-light mx-1"></div>
            
            <span className="text-[30px] font-black tracking-tighter text-oxford-blue flex items-baseline">
              Hor
              {/* Custom 'i' with accent dot */}
              <span className="relative flex flex-col items-center leading-none">
                <span className="absolute -top-[3px] w-[6px] h-[6px] bg-brand-green rounded-full shadow-[0_0_6px_rgba(0,255,145,0.4)] z-10"></span>
                <span className="relative">ı</span> 
              </span>
              zon
            </span>
          </div>
        </div>

        {/* Right Side Navigation with Partner Logo */}
        <div className="flex items-center gap-8 font-bold">
          {/* Partner Logo */}
          <div className="flex items-center">
            <img 
              src={partnerLogo} 
              alt="Partner Logo" 
              className="h-10 w-auto transition-transform hover:scale-105" 
            />
          </div>
          
          {/* Logout Button - Only show if user is logged in */}
          {user && (
            <div className="flex items-center border-l border-border-light pl-8">
              <button
                onClick={handleLogout}
                className="flex items-center gap-2 px-4 py-2 bg-brand-gray text-oxford-blue/60 rounded-full font-semibold text-sm hover:bg-border-light hover:text-oxford-blue transition-colors"
                title="Logout"
              >
                <LogOut size={16} />
                <span className="hidden sm:inline">Logout</span>
              </button>
            </div>
          )}
        </div>

      </div>
    </nav>
  );
};

export default Navbar;