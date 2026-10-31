import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('answer charts and hidden dashboard are lazy boundaries, not static Recharts dependencies', () => {
  const answer = readFileSync(new URL('../src/components/User/AssistantAnswerCard.jsx', import.meta.url), 'utf8');
  const workspace = readFileSync(new URL('../src/components/User/UserWorkspace.jsx', import.meta.url), 'utf8');
  assert.doesNotMatch(answer, /from ['"]recharts['"]/);
  assert.match(answer, /lazy\(\(\) => import\('\.\/AnalyticsChart'\)\)/);
  assert.match(answer, /<ChartViewport[\s\S]*<Suspense[\s\S]*<AnalyticsChart/);
  assert.match(workspace, /lazy\(\(\) => import\('\.\/Dashboard\/DashboardTab'\)\)/);
  assert.doesNotMatch(workspace, /import DashboardTab from/);
});

test('history restoration owns the initial catalog request without a competing automatic loader', () => {
  const workspace = readFileSync(new URL('../src/components/User/UserWorkspace.jsx', import.meta.url), 'utf8');
  const hook = readFileSync(new URL('../src/hooks/useResource.js', import.meta.url), 'utf8');
  assert.match(workspace, /useResource\(loadCatalog, \{ autoLoad: false \}\)/);
  assert.match(hook, /if \(autoLoad\) store\.load\(\)/);
});
