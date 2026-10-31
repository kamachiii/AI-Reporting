import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import postcss from 'postcss';
import {Linter} from 'eslint';

test('shared interaction policy covers cursor, keyboard focus, disabled controls and hover-capable devices',()=>{
  const css=postcss.parse(readFileSync(new URL('../src/index.css',import.meta.url),'utf8'));
  const policies=[];
  css.walkRules(rule=>{if(rule.selector.includes('button'))policies.push(rule);});
  assert.ok(policies.length>=3,'shared policy selectors must exist');
  const has=(property,value)=>policies.some(rule=>rule.nodes.some(node=>node.prop===property && node.value===value));
  assert.ok(has('cursor','pointer'));
  assert.ok(has('cursor','not-allowed'));
  assert.ok(policies.some(rule=>rule.selector.includes('button:disabled') && rule.parent.name==='layer' && rule.parent.params==='utilities'),'disabled policy must override plain cursor-pointer utilities');
  assert.ok(policies.some(rule=>rule.selector.includes(':focus-visible')));
  assert.ok(policies.some(rule=>rule.parent.type==='atrule' && rule.parent.params.includes('hover: hover')));
});

test('sortable table headers use native buttons rather than click-only TH elements',()=>{
  const linter=new Linter();
  const rule={create(context){return {JSXOpeningElement(node){
    if(node.name.name==='th' && node.attributes.some(attribute=>attribute.name?.name==='onClick'))context.report({node,message:'Use SortableHeader with a native button.'});
  }};}};
  const root=fileURLToPath(new URL('../src/components',import.meta.url));
  const inspect=folder=>{
    for(const entry of readdirSync(folder,{withFileTypes:true})) {
      const path=join(folder,entry.name);
      if(entry.isDirectory())inspect(path);
      else if(entry.name.endsWith('.jsx')) {
        const messages=linter.verify(readFileSync(path,'utf8'),[{languageOptions:{parserOptions:{ecmaFeatures:{jsx:true}}},plugins:{ui:{rules:{'native-sort':rule}}},rules:{'ui/native-sort':'error'}}],{allowInlineConfig:false});
        assert.equal(messages.length,0,`${path}: ${messages.map(message=>message.message).join('; ')}`);
      }
    }
  };
  inspect(root);
});
