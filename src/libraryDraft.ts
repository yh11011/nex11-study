import {useEffect, useRef, useState} from 'react';

export type LibraryDraft = {note:string; minutes:number; status:string};
export function libraryDraftKey(token:string, itemId:string) {
  try {
    const payload=token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/');
    const sub=JSON.parse(atob(payload)).sub;
    return typeof sub==='string' && sub ? `study_library_draft:${encodeURIComponent(sub)}:${itemId}` : '';
  } catch { return ''; }
}
function same(a:LibraryDraft,b:LibraryDraft){return a.note===b.note && a.minutes===b.minutes && a.status===b.status;}
function valid(value:unknown):value is LibraryDraft {
  const d=value as LibraryDraft;
  return Boolean(d && typeof d.note==='string' && d.note.length<=20000 && Number.isInteger(d.minutes)
    && d.minutes>=0 && d.minutes<=100000 && ['new','working','done'].includes(d.status));
}
export function useLibraryDraft(token:string,itemId:string,initial:LibraryDraft) {
  const key=libraryDraftKey(token,itemId);
  const [state,setState]=useState(()=>{
    try {const raw=key && localStorage.getItem(key);const value=raw ? JSON.parse(raw) : null;return valid(value)?value:initial;}
    catch {return initial;}
  });
  const [storageError,setStorageError]=useState('');
  const current=useRef(state),saved=useRef(initial);
  const [restored,setRestored]=useState(()=>!same(state,initial));
  const dirty=!same(state,saved.current);
  function persist(next:LibraryDraft) {
    if(!key)return;
    try {
      if(same(next,saved.current))localStorage.removeItem(key);
      else localStorage.setItem(key,JSON.stringify(next));
      setStorageError('');
    } catch {setStorageError('無法儲存本機草稿，請先保存進度再離開。');}
  }
  function update(patch:Partial<LibraryDraft>) {
    const next={...current.current,...patch};current.current=next;persist(next);setState(next);
  }
  function markSaved(snapshot:LibraryDraft) {
    saved.current=snapshot;setRestored(false);persist(current.current);setState({...current.current});
  }
  useEffect(()=>{
    if(!dirty)return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue='';};
    window.addEventListener('beforeunload',warn);
    return()=>window.removeEventListener('beforeunload',warn);
  },[dirty]);
  return {state,update,markSaved,dirty,restored,storageError};
}
