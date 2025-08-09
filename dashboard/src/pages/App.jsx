
import React, { useEffect, useState } from 'react'
import axios from 'axios'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

export default function App() {
  const [token, setToken] = useState('')
  const [services, setServices] = useState([])
  const [algo, setAlgo] = useState('weighted_round_robin')
  const [chart, setChart] = useState([])

  useEffect(() => {
    // quick login using seed
    axios.post('/api/login', { email: 'admin@example.com', password: 'admin123'} , { baseURL: 'http://localhost:9000' })
      .then(res => setToken(res.data.token))
  }, [])

  useEffect(() => {
    if (!token) return
    axios.get('/services', { baseURL: 'http://localhost:9000', headers: { Authorization: `Bearer ${token}` } })
      .then(res => setServices(res.data))
  }, [token])

  useEffect(() => {
    const id = setInterval(() => {
      const t = new Date().toLocaleTimeString()
      setChart(prev => [...prev.slice(-30), { t, rps: Math.floor(10 + Math.random()*40) }])
    }, 1000)
    return () => clearInterval(id)
  }, [])

  const updateAlgo = async (name, algo) => {
    await axios.post(`/admin/services/${name}/algo`, { algo }, { baseURL: 'http://localhost:8080' })
    setAlgo(algo)
  }

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">API Load Balancer</h1>
        <div className="text-sm opacity-80">Dashboard</div>
      </header>

      <section className="grid grid-cols-3 gap-4">
        <div className="bg-neutral-900/60 p-4 rounded-xl border border-neutral-800">
          <div className="text-xs opacity-70">Algorithm</div>
          <div className="text-lg font-medium">{algo}</div>
          <div className="mt-3 space-x-2">
            <button className="px-3 py-1 bg-neutral-800 rounded-lg border border-neutral-700"
              onClick={() => updateAlgo('compute', 'weighted_round_robin')}>Weighted RR</button>
            <button className="px-3 py-1 bg-neutral-800 rounded-lg border border-neutral-700"
              onClick={() => updateAlgo('compute', 'least_connections')}>Least Conn</button>
          </div>
        </div>
        <div className="bg-neutral-900/60 p-4 rounded-xl border border-neutral-800">
          <div className="text-xs opacity-70">Services</div>
          <ul className="mt-2 text-sm space-y-1">
            {services.map(s => (
              <li key={s.name} className="flex items-center justify-between">
                <span className="font-medium">{s.name}</span>
                <span className="opacity-70">{s.algo}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="bg-neutral-900/60 p-4 rounded-xl border border-neutral-800">
          <div className="text-xs opacity-70">Docs</div>
          <a href="http://localhost:9000/docs" className="underline" target="_blank" rel="noreferrer">Admin API</a>
        </div>
      </section>

      <section className="bg-neutral-900/60 p-4 rounded-xl border border-neutral-800">
        <div className="text-sm mb-2">Requests per second (simulated for demo)</div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chart}>
              <XAxis dataKey="t" hide />
              <YAxis />
              <Tooltip />
              <Line type="monotone" dataKey="rps" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  )
}
