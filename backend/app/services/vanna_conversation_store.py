"""Official Vanna ConversationStore backed by the application's core database."""
import json
import re
from copy import deepcopy
from functools import wraps
from uuid import uuid4
from vanna.core.storage import ConversationStore, Conversation, Message


class NativeContextUnavailable(RuntimeError):
    pass


class NativeContextConflict(NativeContextUnavailable):
    pass


def storage_operation(method):
    @wraps(method)
    async def wrapped(self,*args,**kwargs):
        try:
            return await method(self,*args,**kwargs)
        except (PermissionError, NativeContextUnavailable) as error:
            self.last_error=error
            raise
        except Exception as error:
            failure=NativeContextUnavailable('Penyimpanan konteks chat tidak tersedia. Permintaan belum selesai.')
            self.last_error=failure
            raise failure from error
    return wrapped


def _object(value):
    value=json.loads(value) if isinstance(value,str) else value
    if not isinstance(value,dict):
        raise NativeContextUnavailable('Konteks percakapan tersimpan tidak valid.')
    return value


class CoreConversationStore(ConversationStore):
    def __init__(self,pool,conversation_id,user_id,branch_code,*,stream_key='main',bootstrap=None):
        if not re.fullmatch(r'[\w:.-]{1,100}',stream_key):raise ValueError('invalid conversation stream')
        self.pool=pool;self.app_id=int(conversation_id);self.user_id=int(user_id)
        self.branch=branch_code;self.stream=stream_key;self.bootstrap=bootstrap or []
        self.sdk_id=f'dms:{self.app_id}:{stream_key}'
        self.sdk_user_id=f'dms-user-{self.user_id}'
        self.last_error=None
        self.failure_context=None
        self.lease_token=str(uuid4())
        self.lease_held=False
        # Review 3.17: selama lease dipegang, permintaan lain tidak boleh menulis state stream ini, jadi state
        # cukup dibaca sekali per permintaan. Tulisan sendiri diterapkan ke salinan ini dengan aturan yang sama
        # dengan `state || patch` di PostgreSQL (gabung tingkat atas, nilai lewat serialisasi JSON yang sama).
        self._state_cache=None

    @storage_operation
    async def acquire_lease(self,seconds=630):
        await self._authorize()
        token=await self.pool.fetchval('INSERT INTO vanna_conversation_states(conversation_id,stream_key,processing_token,processing_until) '
            'SELECT c.id,$4,$5,now()+make_interval(secs=>$6) FROM conversations c '
            'WHERE c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 '
            'ON CONFLICT(conversation_id,stream_key) DO UPDATE SET processing_token=EXCLUDED.processing_token,processing_until=EXCLUDED.processing_until '
            'WHERE vanna_conversation_states.processing_token IS NULL OR vanna_conversation_states.processing_until<now() RETURNING processing_token',
            self.app_id,self.user_id,self.branch,self.stream,self.lease_token,float(seconds))
        if token!=self.lease_token:
            raise NativeContextConflict('Chat ini masih memproses permintaan sebelumnya. Konteksnya tidak ditimpa.')
        self.lease_held=True
        self._state_cache=None

    @storage_operation
    async def release_lease(self):
        await self.pool.execute('UPDATE vanna_conversation_states s SET processing_token=NULL,processing_until=NULL '
            'FROM conversations c WHERE s.conversation_id=c.id AND c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 '
            'AND s.stream_key=$4 AND s.processing_token=$5',self.app_id,self.user_id,self.branch,self.stream,self.lease_token)
        self.lease_held=False
        self._state_cache=None

    async def _authorize(self,sdk_id=None,user=None):
        if sdk_id is not None and sdk_id!=self.sdk_id:raise PermissionError('Percakapan tidak tersedia.')
        if user is not None and user.id!=self.sdk_user_id:raise PermissionError('Percakapan bukan milik pengguna.')
        owned=await self.pool.fetchval('SELECT id FROM conversations WHERE id=$1 AND user_id=$2 AND branch_code=$3',
            self.app_id,self.user_id,self.branch)
        if not owned:raise PermissionError('Percakapan tidak tersedia untuk pengguna/cabang.')

    async def _row(self):
        return await self.pool.fetchrow('SELECT s.transcript,s.state,s.revision FROM vanna_conversation_states s '
            'JOIN conversations c ON c.id=s.conversation_id WHERE c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 AND s.stream_key=$4',
            self.app_id,self.user_id,self.branch,self.stream)

    @storage_operation
    async def load_state(self):
        if self.lease_held and self._state_cache is not None:
            return deepcopy(self._state_cache)
        await self._authorize()
        row=await self._row()
        state=_object(row['state']) if row else {}
        if self.lease_held:
            self._state_cache=deepcopy(state)
        return state

    @storage_operation
    async def patch_state(self,patch):
        await self._authorize()
        state=json.dumps(patch,ensure_ascii=False,default=str)
        if self.lease_held:
            # Review 3.18: pemegang lease hanya boleh menulis selama lease masih miliknya dan belum kedaluwarsa.
            # Lease yang habis bisa sudah diambil permintaan lain; tulisan lama tidak boleh menimpa konteksnya.
            ok=await self.pool.fetchval('UPDATE vanna_conversation_states s SET state=s.state || $6::jsonb,updated_at=now() '
                'FROM conversations c WHERE s.conversation_id=c.id AND c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 '
                'AND s.stream_key=$4 AND s.processing_token=$5 AND s.processing_until>now() RETURNING 1',
                self.app_id,self.user_id,self.branch,self.stream,self.lease_token,state)
            if not ok:
                self._state_cache=None
                raise NativeContextConflict('Waktu pemrosesan chat ini sudah habis. Konteks tidak ditimpa.')
            if self._state_cache is not None:
                self._state_cache.update(json.loads(state))
            return
        await self.pool.execute('INSERT INTO vanna_conversation_states(conversation_id,stream_key,state) '
            'SELECT c.id,$4,$5::jsonb FROM conversations c WHERE c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 '
            'ON CONFLICT(conversation_id,stream_key) DO UPDATE SET state=vanna_conversation_states.state || EXCLUDED.state,updated_at=now()',
            self.app_id,self.user_id,self.branch,self.stream,state)

    @storage_operation
    async def create_conversation(self,conversation_id,user,initial_message):
        await self._authorize(conversation_id,user)
        conversation=Conversation(id=conversation_id,user=user,messages=[Message(role='user',content=initial_message)])
        await self.update_conversation(conversation)
        return conversation

    @storage_operation
    async def get_conversation(self,conversation_id,user):
        await self._authorize(conversation_id,user)
        row=await self._row()
        if row and row['transcript']:
            data=_object(row['transcript'])
            # Current principal replaces stored identity/permissions.
            data['user']=user.model_dump(mode='json')
            result=Conversation.model_validate(data)
        elif self.bootstrap:
            result=Conversation(id=conversation_id,user=user,messages=[Message.model_validate(m) for m in self.bootstrap])
        else:
            return None
        result.metadata['_core_revision']=int(row['revision']) if row else 0
        return result

    @storage_operation
    async def update_conversation(self,conversation):
        await self._authorize(conversation.id,conversation.user)
        expected=int(conversation.metadata.get('_core_revision',0))
        data=conversation.model_dump(mode='json');data['metadata'].pop('_core_revision',None)
        revision=await self.pool.fetchval('INSERT INTO vanna_conversation_states(conversation_id,stream_key,transcript,revision) '
            'SELECT c.id,$4,$5::jsonb,1 FROM conversations c WHERE c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 '
            'ON CONFLICT(conversation_id,stream_key) DO UPDATE SET transcript=EXCLUDED.transcript, '
            'revision=vanna_conversation_states.revision+1,updated_at=now() '
            'WHERE vanna_conversation_states.revision=$6 RETURNING revision',
            self.app_id,self.user_id,self.branch,self.stream,json.dumps(data,ensure_ascii=False),expected)
        if revision is None:raise NativeContextConflict('Percakapan berubah saat diproses. Konteks baru tidak ditimpa.')
        conversation.metadata['_core_revision']=int(revision)

    @storage_operation
    async def delete_conversation(self,conversation_id,user):
        await self._authorize(conversation_id,user)
        result=await self.pool.execute('DELETE FROM vanna_conversation_states s USING conversations c '
            'WHERE s.conversation_id=c.id AND c.id=$1 AND c.user_id=$2 AND c.branch_code=$3 AND s.stream_key=$4',
            self.app_id,self.user_id,self.branch,self.stream)
        return result=='DELETE 1'

    async def list_conversations(self,user,limit=50,offset=0):
        await self._authorize(user=user)
        result=await self.get_conversation(self.sdk_id,user)
        return [result] if result and offset==0 and limit>0 else []


class BudgetedConversationFilter:
    """Keep whole user turns and tool-call/result pairs within the prompt budget.

    compact_earlier_tools: giliran SEBELUMNYA diringkas menjadi pesan pengguna
    dan teks jawaban asisten; pasangan tool-call/tool-result lama dibuang.
    Hasil query lama bisa sampai ~24 rb karakter per panggilan dan sudah
    diwakili konteks native (active_request + successful_result) di system
    prompt, jadi mengirimnya lagi hanya menambah token dan latensi. Giliran
    yang sedang berjalan selalu utuh agar loop tool tetap sah.
    """
    def __init__(self,max_chars=48000,compact_earlier_tools=True):
        self.max_chars=max_chars;self.compact_earlier_tools=compact_earlier_tools

    @staticmethod
    def _compact(turn):
        kept=[]
        for message in turn:
            if message.role=='user':kept.append(message)
            elif message.role=='assistant' and (message.content or '').strip():
                kept.append(message.model_copy(update={'tool_calls':None}) if message.tool_calls else message)
        return kept

    async def filter_messages(self,messages):
        turns=[]
        for message in messages:
            if message.role=='user' or not turns:turns.append([])
            turns[-1].append(message)
        if self.compact_earlier_tools and len(turns)>1:
            turns=[self._compact(turn) for turn in turns[:-1]]+[turns[-1]]
            turns=[turn for turn in turns if turn]
        selected=[];size=0
        for turn in reversed(turns):
            length=sum(len(m.model_dump_json()) for m in turn)
            if selected and size+length>self.max_chars:break
            selected=turn+selected;size+=length
        return selected


def bootstrap_messages(history):
    """Old UI history is real conversation, never invented historic tool calls."""
    result=[]
    for entry in history:
        if entry.get('role') not in {'user','assistant'}:continue
        text=str(entry.get('text') or '')
        if entry.get('result_context'):
            evidence=deepcopy(entry['result_context'])
            for tab in evidence.get('tabs',[]):
                tab['rows']=tab.get('rows',[])[:10]
                tab['sample_complete']=tab.get('row_count',0)<=10 and not tab.get('truncated')
            text+='\nBukti hasil tersimpan: '+json.dumps(evidence,ensure_ascii=False,default=str)
        if text:result.append({'role':entry['role'],'content':text,'metadata':{'source':'legacy_app_history'}})
    return result
