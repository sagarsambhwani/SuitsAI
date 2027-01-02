import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './style.css'
import App from './App'
import { examples } from './data'
const root = createRoot(document.getElementById('root')!)
root.render(<p className="loading">Opening your workspace…</p>)
const saved = document.getElementById('bundled')
const source = saved
  ? Promise.resolve(JSON.parse(saved.textContent || 'null'))
  : fetch('./examples.json').then((response) => response.json())
source
  .then((data) => {
    root.render(<App runs={examples.parse(data).runs} />)
  })
  .catch(() =>
    root.render(
      <p className="loading">
        The saved reports could not be loaded.{' '}
        <button onClick={() => location.reload()}>Try again</button>
      </p>,
    ),
  )
