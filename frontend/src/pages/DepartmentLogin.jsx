import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../context/AuthContext';

const DEPARTMENTS = [
  { id: 'public-works', name: 'Public Works', email: 'publicworks@nagriksetu.gov.in', icon: 'construction' },
  { id: 'sanitation', name: 'Sanitation', email: 'sanitation@nagriksetu.gov.in', icon: 'delete' },
  { id: 'water', name: 'Water Authority', email: 'water@nagriksetu.gov.in', icon: 'water_drop' },
  { id: 'electricity', name: 'Electricity Board', email: 'electricity@nagriksetu.gov.in', icon: 'bolt' },
  { id: 'safety', name: 'Municipal Safety', email: 'safety@nagriksetu.gov.in', icon: 'shield' },
  { id: 'admin', name: 'System Admin', email: '', icon: 'admin_panel_settings' },
];

export default function DepartmentLogin() {
  const [selected, setSelected] = useState(DEPARTMENTS[0]);
  const [email, setEmail] = useState(DEPARTMENTS[0].email);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const passwordRef = useRef(null);
  const { login } = useAuth();
  const navigate = useNavigate();

  const handleSelectDept = (dept) => {
    setSelected(dept);
    setEmail(dept.email);
    setError('');
    setTimeout(() => passwordRef.current?.focus(), 50);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const user = await login(email.trim(), password);
      if (user.role !== 'admin' && user.role !== 'department') {
        setError('This portal is for Department Officers and Administrators only.');
        return;
      }
      navigate('/admin');
    } catch (err) {
      setError(err.response?.data?.message || err.response?.data?.error || 'Invalid credentials');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-warm-bg" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass-card"
        style={{ width: '100%', maxWidth: '640px', padding: '2.25rem' }}
      >
        <div style={{ textAlign: 'center', marginBottom: '1.5rem' }}>
          <Link to="/" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', color: 'var(--primary)', fontWeight: 800, fontSize: '1.25rem', textDecoration: 'none', marginBottom: '0.75rem' }}>
            <span className="material-symbols-outlined filled">account_balance</span>
            <span>Nagrik Setu</span>
          </Link>
          <h1 style={{ fontSize: '1.5rem', fontWeight: 800, marginBottom: '0.35rem' }}>Official & Department Portal</h1>
          <p style={{ color: 'var(--on-surface-variant)', fontSize: '0.875rem' }}>
            Select your department to prefill your official email, then enter your password.
          </p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.65rem', marginBottom: '1.5rem' }}>
          {DEPARTMENTS.map((dept) => {
            const active = selected.id === dept.id;
            return (
              <button
                key={dept.id}
                type="button"
                onClick={() => handleSelectDept(dept)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                  padding: '0.75rem',
                  borderRadius: 'var(--radius-md)',
                  border: active ? '2px solid var(--primary)' : '1px solid rgba(148,163,184,0.35)',
                  background: active ? 'rgba(30,58,138,0.08)' : 'rgba(255,255,255,0.75)',
                  color: active ? 'var(--primary)' : 'var(--on-surface)',
                  fontWeight: 700,
                  fontSize: '0.82rem',
                  cursor: 'pointer',
                  textAlign: 'left',
                }}
              >
                <span className="material-symbols-outlined" style={{ fontSize: '1.15rem' }}>{dept.icon}</span>
                <span>{dept.name}</span>
              </button>
            );
          })}
        </div>

        {error && (
          <div style={{ padding: '0.75rem 1rem', background: 'var(--error-container)', color: 'var(--error)', borderRadius: 'var(--radius-md)', fontSize: '0.875rem', marginBottom: '1rem' }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div className="form-group">
            <label className="form-label" htmlFor="dept-email">Official Email</label>
            <input
              id="dept-email"
              className="form-input"
              type="email"
              required
              placeholder="officer@nagriksetu.gov.in"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="dept-password">Password</label>
            <input
              ref={passwordRef}
              id="dept-password"
              className="form-input"
              type="password"
              required
              placeholder="Enter department/admin password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%', padding: '0.85rem' }}>
            {loading ? 'Signing in...' : `Sign In as ${selected.name}`}
          </button>
        </form>

        <div style={{ marginTop: '1.25rem', textAlign: 'center', fontSize: '0.85rem' }}>
          <Link to="/auth" style={{ color: 'var(--primary)', fontWeight: 600, textDecoration: 'none' }}>
            ← Back to Citizen Sign In / Register
          </Link>
        </div>
      </motion.div>
    </div>
  );
}
