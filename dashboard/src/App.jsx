import { useEffect, useState } from 'react'

const MEDALS = ['🥇','🥈','🥉']

export default function App() {
  const [ranking, setRanking] = useState([])

  useEffect(() => {
    const sseUrl = import.meta.env.VITE_SSE_URL || 'http://localhost:5001/sse/ranking'
    const es = new EventSource(sseUrl)
    es.onmessage = (e) => setRanking(JSON.parse(e.data))
    return () => es.close()
  }, [])

  return (
    <div style={{maxWidth:500,margin:'2rem auto',fontFamily:'sans-serif'}}>
      <h1 style={{fontSize:22,marginBottom:4}}>🏆 Placar do Torneio</h1>
      <p style={{color:'#888',fontSize:13,marginBottom:16}}>Atualiza automaticamente via SSE</p>
      <table style={{width:'100%',borderCollapse:'collapse'}}>
        <thead>
          <tr style={{borderBottom:'2px solid #eee',textAlign:'left'}}>
            <th style={{padding:'8px 4px',fontSize:12,color:'#888'}}>POS</th>
            <th style={{padding:'8px 4px',fontSize:12,color:'#888'}}>JOGADOR</th>
            <th style={{padding:'8px 4px',fontSize:12,color:'#888',textAlign:'right'}}>PTS</th>
          </tr>
        </thead>
        <tbody>
          {ranking.map((row, i) => (
            <tr key={row.player} style={{borderBottom:'1px solid #f0f0f0'}}>
              <td style={{padding:'10px 4px',fontSize:18}}>{MEDALS[i] || i+1}</td>
              <td style={{padding:'10px 4px',fontWeight:500}}>{row.player}</td>
              <td style={{padding:'10px 4px',textAlign:'right',fontWeight:700,
                          color:'#1D9E75',fontSize:16}}>{row.score}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {ranking.length === 0 && (
        <p style={{textAlign:'center',color:'#aaa',marginTop:40}}>
          Aguardando partidas...
        </p>
      )}
    </div>
  )
}