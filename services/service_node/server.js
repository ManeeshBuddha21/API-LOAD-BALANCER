
const express = require('express')
const app = express()
const port = 7002

app.get('/work', async (req, res) => {
  const delay = parseFloat(req.query.delay || '0.05')
  const failRate = parseFloat(req.query.fail_rate || '0.0')
  await new Promise(r => setTimeout(r, Math.floor(delay*1000)))
  if (Math.random() < failRate) {
    return res.status(500).json({ error: 'random failure' })
  }
  res.json({ service: 'svc_node', delay, ok: true })
})

app.listen(port, () => console.log(`svc_node listening on ${port}`))
