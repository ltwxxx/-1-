const API_BASE = 'http://127.0.0.1:8000';

const form = document.querySelector('#quote-form');
const parseBtn = document.querySelector('#parse-btn');
const debugOutput = document.querySelector('#debug-output');
const resultTable = document.querySelector('#result-table');

function collectInput() {
  const data = new FormData(form);
  const quantity = data.get('quantity');
  return {
    name: data.get('name'),
    feature: data.get('feature'),
    unit: data.get('unit') || null,
    quantity: quantity ? Number(quantity) : null,
    country: data.get('country') || null,
  };
}

async function postJson(path, payload) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const json = await response.json();
  if (!response.ok) {
    throw new Error(JSON.stringify(json, null, 2));
  }
  return json;
}

function showDebug(data) {
  debugOutput.textContent = JSON.stringify(data, null, 2);
}

function renderResults(results = []) {
  if (!results.length) {
    resultTable.textContent = '暂无结果';
    return;
  }
  const rows = results.map((item) => `
    <tr>
      <td>${item.idx ?? ''}</td>
      <td>${item.category ?? ''}</td>
      <td>${item.name ?? ''}</td>
      <td>${item.brand ?? ''}</td>
      <td>${item.country ?? ''}</td>
      <td>${item.price ?? ''}</td>
      <td>${item.total_unit_cost ?? ''}</td>
      <td>${item.match_score ?? ''}</td>
      <td>${item.need_manual_review ? '是' : '否'}</td>
      <td>${item.match_reason ?? ''}</td>
    </tr>
  `).join('');
  resultTable.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>编号</th><th>分类</th><th>名称</th><th>品牌</th><th>地区</th>
          <th>单价</th><th>总单位成本</th><th>评分</th><th>人工确认</th><th>原因</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

parseBtn.addEventListener('click', async () => {
  resultTable.textContent = '暂无结果';
  showDebug({ status: '解析中...' });
  try {
    const data = await postJson('/api/parse-input', collectInput());
    showDebug(data);
  } catch (error) {
    showDebug({ error: String(error) });
  }
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  showDebug({ status: '匹配中...' });
  renderResults([]);
  try {
    const data = await postJson('/api/match', {
      input: collectInput(),
      mode: 'fast',
      limit: 10,
    });
    showDebug(data);
    renderResults(data.results || []);
  } catch (error) {
    showDebug({ error: String(error) });
  }
});