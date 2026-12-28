import React from 'react';
import ReactDOM from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import App from './App';
import './index.css';
import { initDocumentThemeFromStorage } from './theme/documentTheme';

initDocumentThemeFromStorage();
const router = createBrowserRouter([{ path: '*', element: <>
  <App />
  <Toaster position="bottom-right" toastOptions={{ style: {
    background: 'var(--color-card)', color: 'var(--color-text-primary)', border: '1px solid var(--color-border)', fontSize: '0.875rem',
  } }} />
</>, errorElement: <main className="p-8"><h1 className="text-xl">Unable to display this page</h1><p role="alert" className="my-4">Reload to try again. Your saved data is retained.</p><button className="btn-primary" onClick={() => window.location.reload()}>Reload</button></main> }]);
ReactDOM.createRoot(document.getElementById('root')).render(<React.StrictMode><RouterProvider router={router} /></React.StrictMode>);
