import { test, expect } from '@playwright/test';

const origin='http://127.0.0.1:5179';

test('browser Back confirms before leaving a KB draft',async ({page})=>{
  await page.addInitScript(()=>{
    localStorage.setItem('user_data',JSON.stringify({role:'admin',username:'navigation-guard-test'}));
  });
  await page.route(/^http:\/\/(127\.0\.0\.1|localhost):8000\//,async route=>{
    const cors={
      // Ikuti origin halaman: tes bisa jalan di localhost atau 127.0.0.1 dengan port berapa pun.
      'access-control-allow-origin':route.request().headers().origin||origin,
      'access-control-allow-headers': 'content-type,x-csrf-token', 'access-control-allow-credentials': 'true',
      'access-control-allow-methods':'GET,POST,PUT,DELETE,OPTIONS',
    };
    if(route.request().method()==='OPTIONS'){
      await route.fulfill({status:204,headers:cors});
      return;
    }
    const path=new URL(route.request().url()).pathname;
    // Aplikasi menyegarkan profil dari /auth/me saat dimuat; tanpa jawaban ini profil admin tertimpa kosong.
    const body=path==='/auth/me'
      ? {role:'admin',username:'navigation-guard-test',csrf_token:'e2e-csrf'}
      : path==='/admin/tenants'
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

  // Back ditahan modal aplikasi (useBlocker), bukan dialog bawaan browser.
  const tanyaTinggal=page.getByRole('dialog',{name:'Tinggalkan halaman ini?'});
  await page.evaluate(()=>history.back());
  await expect(tanyaTinggal).toBeVisible();
  await expect(tanyaTinggal).toContainText('belum disimpan');
  await tanyaTinggal.getByRole('button',{name:'Batal'}).click();
  await expect(tanyaTinggal).toBeHidden();
  await expect(page).toHaveURL(/admin\/basis-pengetahuan$/);
  await expect(page.getByRole('dialog').first()).toBeVisible();

  await page.evaluate(()=>history.back());
  await expect(tanyaTinggal).toBeVisible();
  await tanyaTinggal.getByRole('button',{name:'Tinggalkan'}).click();
  await expect(page).toHaveURL(/admin\/dashboard$/);
});
