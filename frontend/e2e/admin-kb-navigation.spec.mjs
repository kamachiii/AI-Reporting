import { test, expect } from '@playwright/test';

const origin='http://127.0.0.1:5179';

test('browser Back confirms before leaving a KB draft',async ({page})=>{
  await page.addInitScript(()=>{
    localStorage.setItem('access_token','navigation-guard-test');
    localStorage.setItem('user_data',JSON.stringify({role:'admin',username:'navigation-guard-test'}));
  });
  await page.route('http://127.0.0.1:8000/**',async route=>{
    const cors={
      'access-control-allow-origin':origin,
      'access-control-allow-headers':'authorization,content-type',
      'access-control-allow-methods':'GET,POST,PUT,DELETE,OPTIONS',
    };
    if(route.request().method()==='OPTIONS'){
      await route.fulfill({status:204,headers:cors});
      return;
    }
    const path=new URL(route.request().url()).pathname;
    const body=path==='/admin/tenants'
      ? {tenants:[{branch_code:'KB_GUARD',branch_name:'KB Guard',db_engine:'postgresql'}]}
      : path==='/admin/tenants/KB_GUARD/knowledge-base'
        ? {branch_code:'KB_GUARD',knowledge_base:{},sumber:'default'}
        : {};
    await route.fulfill({status:200,headers:{...cors,'content-type':'application/json'},body:JSON.stringify(body)});
  });

  await page.goto('/admin/dashboard');
  await page.getByRole('button',{name:'Knowledge Base'}).click();
  await expect(page.getByRole('heading',{name:'Pengetahuan cabang'})).toBeVisible();
  await page.getByRole('button',{name:'Tambah entri',exact:true}).click();
  await expect(page.getByRole('dialog')).toBeVisible();

  const cancelPrompt=page.waitForEvent('dialog');
  await page.evaluate(()=>history.back());
  const firstDialog=await cancelPrompt;
  expect(firstDialog.message()).toContain('perubahan KB yang belum disimpan');
  await firstDialog.dismiss();
  await expect(page).toHaveURL(/admin\/basis-pengetahuan$/);
  await expect(page.getByRole('dialog')).toBeVisible();

  const acceptPrompt=page.waitForEvent('dialog');
  await page.evaluate(()=>history.back());
  const secondDialog=await acceptPrompt;
  await secondDialog.accept();
  await expect(page).toHaveURL(/admin\/dashboard$/);
});
