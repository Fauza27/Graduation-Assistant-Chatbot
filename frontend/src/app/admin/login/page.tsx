'use client';
// Halaman login admin.

import { useState } from 'react';
import type { FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Eye, EyeOff } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import { adminLogin } from '@/lib/adminAuth';

export default function AdminLogin() {
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [missing, setMissing] = useState({ username: false, password: false });
  const [errorMsg, setErrorMsg] = useState('');

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorMsg('');
    const nextMissing = { username: !username.trim(), password: !password };
    setMissing(nextMissing);
    if (nextMissing.username || nextMissing.password) return;

    setIsSubmitting(true);
    const error = await adminLogin(username, password, rememberMe);
    if (error) {
      setErrorMsg(error);
      setIsSubmitting(false);
    } else {
      router.push('/admin/dashboard');
    }
  };

  return (
    <div className="admin-login-screen">
      <div className="admin-login-brand">
        <div className="admin-login-brand-blob b1" />
        <div className="admin-login-brand-blob b2" />
        <div className="admin-login-brand-content">
          <div className="admin-login-brand-logo">
            <BrandMark />
            <div>
              <div className="b1">STMIK</div>
              <div className="b2">WIDYA CIPTA DHARMA</div>
            </div>
          </div>
          <h1>Admin Dashboard</h1>
          <div className="sub">Chatbot Asisten Virtual RAG</div>
          <p className="desc">Kelola knowledge base, chunk dokumen, dan pantau performa sistem dengan mudah.</p>
        </div>
      </div>

      <div className="admin-login-form-wrap">
        <div className="admin-login-card">
          <div className="admin-login-card-head">
            <h2>Login Admin</h2>
            <p className="body2">Masuk ke akun administrator</p>
          </div>
          <form className="admin-login-form" onSubmit={handleSubmit} noValidate>
            <div className={`field ${missing.username ? 'has-error' : ''}`}>
              <label htmlFor="loginUsername">Username</label>
              <input
                className="input"
                type="text"
                id="loginUsername"
                placeholder="admin"
                autoComplete="username"
                value={username}
                onChange={(event) => {
                  setUsername(event.target.value);
                  setMissing({ ...missing, username: false });
                }}
              />
              <span className="field-error">Username wajib diisi.</span>
            </div>
            <div className={`field ${missing.password ? 'has-error' : ''}`}>
              <label htmlFor="loginPassword">Password</label>
              <div className="input-wrap">
                <input
                  className="input"
                  type={showPassword ? 'text' : 'password'}
                  id="loginPassword"
                  placeholder="••••••••"
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setMissing({ ...missing, password: false });
                  }}
                />
                <button
                  type="button"
                  className="icon-btn input-icon-btn icon-btn-sm"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Sembunyikan password' : 'Tampilkan password'}
                >
                  {showPassword ? <EyeOff className="icon-sm" /> : <Eye className="icon-sm" />}
                </button>
              </div>
              <span className="field-error">Password wajib diisi.</span>
            </div>

            {errorMsg && <p className="admin-login-error" role="alert">{errorMsg}</p>}

            <div className="checkbox-row">
              <input
                type="checkbox"
                id="rememberMe"
                checked={rememberMe}
                onChange={(event) => setRememberMe(event.target.checked)}
              />
              <label htmlFor="rememberMe">Ingat saya</label>
            </div>
            <button type="submit" className="btn btn-primary btn-block" disabled={isSubmitting}>
              {isSubmitting ? 'Memproses...' : 'Masuk'}
            </button>
          </form>
          <p className="caption admin-login-footnote">© 2026 STMIK Widya Cipta Dharma</p>
        </div>
      </div>
    </div>
  );
}
