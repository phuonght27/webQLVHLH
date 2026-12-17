import React, { useEffect, useState } from 'react';
import { api, downloadApi } from './api';
import ActionMenu from './ActionMenu';
import AssignmentSearch from './AssignmentSearch';
import FilterButton from './FilterButton';
import SidebarIcon from './SidebarIcon';
import LearningData from './LearningData';
import RetakeReview from './RetakeReview';
import ClassManagement from './ClassManagement';
import Homework from './Homework';
import SubmissionProgress from './SubmissionProgress';
import GradeEntry from './GradeEntry';
import GradeSingleAdd from './GradeSingleAdd';
import './super-admin.css';

const groups=[
 ['Tài khoản & Chi nhánh',[['accounts','Quản lý tài khoản','accounts'],['branches','Quản lý chi nhánh','classes']]],
 ['Quản lý Lớp học',[['courses','Khóa học','courses'],['shifts','Ca học','shifts'],['rooms','Phòng học','classes'],['classes','Danh sách lớp học','classes'],['enrollments','Thành viên lớp','classes'],['schedules','Lịch học','schedules'],['sessions','Buổi học','schedules']]],
 ['Quản lý Bài tập',[['assignments','Danh sách bài tập','assignments'],['allocations','Giao bài cho lớp','assignments'],['submissions','Bài nộp & Trạng thái','progress'],['comments','Nhận xét bài tập','assignments']]],
 ['Điểm & Học lại',[['grades','Quản lý điểm','grades'],['exam-types','Loại kiểm tra','grades'],['criteria','Tiêu chí học lại','grades'],['retakes','Yêu cầu học lại','learning'],['retake-check','Tra cứu điều kiện học lại','learning'],['summary','Dữ liệu học tập','learning']]],
 ['Quản trị hệ thống',[['logs','Nhật ký thay đổi','progress'],['configuration','Cấu hình hệ thống','shifts'],['backup','Sao lưu dữ liệu','learning']]],
];
const [accountGroup, classGroup, assignmentGroup, [, gradeAndLearningItems]] = groups;
const gradeSetup = gradeAndLearningItems.find(([key]) => key === 'exam-types');
const learningItems = gradeAndLearningItems.filter(([key]) => key !== 'grades' && key !== 'exam-types');
const sidebarGroups = [
  ['Trang chủ', [['overview', 'Trang chủ', 'home']]],
  ['Tổng quan hệ thống', [['system-overview', 'Tổng quan hệ thống', 'home']]],
  ['Quản lý tài khoản', [accountGroup[1][0]]],
  classGroup,
  assignmentGroup,
  ['Quản lý Điểm', [['grades', 'Danh sách điểm', 'grades'], gradeSetup]],
  ['Quản lý Dữ liệu Học tập', learningItems],
];
const groupIcons=['home','progress','accounts','class-group','assignments','grades','learning'];
const labels={overview:'Trang chủ','system-overview':'Tổng quan hệ thống',...Object.fromEntries(groups.flatMap(g=>g[1]).map(([k,t])=>[k,t])),grades:'Quản lý Điểm'};
const overviewNumber = new Intl.NumberFormat('vi-VN');
const date=value=>value?new Date(value).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}):'—';
const display=value=>value===null||value===undefined||value===''?'—':typeof value==='boolean'?value?'Có':'Không':String(value);
const fieldLabels={username:'Mã tài khoản',is_active:'Đang hoạt động',branch:'Chi nhánh',teacher:'Giáo viên phụ trách',id:'ID',role:'Vai trò',created_at:'Ngày tạo',updated_at:'Ngày cập nhật',archived_at:'Ngày lưu trữ',submitted_at:'Thời điểm nộp',late_override:'Ngoại lệ nộp muộn',invalid:'Không hợp lệ',edited:'Đã chỉnh sửa',content:'Nội dung',review_note:'Lý do xét duyệt',status:'Trạng thái'};
function Modal({title,close,children}) {return <div className="overlay"><section className="modal sa-modal" role="dialog" aria-modal="true" aria-label={title}><button className="close" aria-label="Đóng" onClick={close}>×</button><h2>{title}</h2>{children}</section></div>;}

const sharedKinds = ["courses", "shifts", "classes", "schedules", "assignments", "submissions", "accounts", "grades"];

export default function SuperAdmin({user,onLogout,onOpenProfile,profileToast,rememberInitialPassword,findInitialPassword,renderWelcome,renderRecords,configuration,reloadSite}) {
 const [expandedGroups,setExpandedGroups]=useState({});
 const [filtersOpen,setFiltersOpen]=useState(false);
 const [historyKind,setHistoryKind]=useState(null);
 const [showArchived,setShowArchived]=useState(false);
 const [kind,setKind]=useState('overview'),[branches,setBranches]=useState([]),[result,setResult]=useState(null),[detail,setDetail]=useState(null),[modal,setModal]=useState(null);
 const [assignmentQuery,setAssignmentQuery]=useState(''),[assignmentSearchVersion,repeatAssignmentSearch]=useState(0);
 const [branch,setBranch]=useState(''),[q,setQ]=useState(''),[active,setActive]=useState('1'),[page,setPage]=useState(1),[relation,setRelation]=useState(null);
 const [error,setError]=useState(''),[toast,setToast]=useState(''),[version,refresh]=useState(0),[collapsed,collapse]=useState(()=>window.innerWidth<700);
 useEffect(()=>{const media=window.matchMedia("(max-width: 700px)");const resize=event=>collapse(event.matches);media.addEventListener("change",resize);return()=>media.removeEventListener("change",resize);},[]);
 const shared = sharedKinds.includes(kind) && !showArchived && !detail && !relation;
 const initialPassword = kind === 'accounts' && findInitialPassword(detail);
 async function run(action) {
   setError("");
   try { return await action(); } catch (error) { setError(error.message); return null; }
 }
 function notify(message) {
   setToast(message);
   setTimeout(() => setToast(""), 5000);
 }
 useEffect(() => {
   if (!filtersOpen) return;
   let current = true;
   api("super-admin/overview/?branches_only=1")
     .then(data => { if (current) setBranches(data.branches); })
     .catch(error => { if (current) setError(error.message); });
   return () => { current = false; };
 }, [filtersOpen, version]);
 function navigate(k,id=null,filter=null){const group=sidebarGroups.find(([_,items])=>items.some(([key])=>key===k));if(group)setExpandedGroups(v=>({...v,[group[0]]:true}));if(k===kind)refresh(v=>v+1);if(window.innerWidth<700)collapse(true);setKind(k);setShowArchived(!!id || !!filter);setActive('1');setHistoryKind(null);setDetail(null);setResult(null);setQ('');setAssignmentQuery('');setFiltersOpen(false);setPage(1);setRelation(filter);setError('');if(id)api(`super-admin/${k}/${id}/`).then(setDetail).catch(e=>setError(e.message));}
 function openFromOverview(key) {
   navigate(key);
   window.scrollTo(0, 0);
 }
 useEffect(()=>{
  let live=true;setError('');
  if(shared || ['overview','system-overview','backup','configuration','summary','retake-check'].includes(kind))return;
  const endpoint=kind==='logs'?`super-admin/logs/?page=${page}&q=${encodeURIComponent(q)}`:`super-admin/${kind}/?page=${page}&branch=${branch}&active=${active}&q=${encodeURIComponent(q)}${relation?`&relation=${relation.relation}&value=${relation.value}`:''}`;
  api(endpoint).then(r=>{if(live)setResult(r);}).catch(e=>{if(live)setError(e.message);});return()=>{live=false;};
 },[kind,branch,q,active,page,relation,version,assignmentSearchVersion,shared]);
 async function show(row){setError('');try{setDetail(await api(`super-admin/${kind}/${row.id}/`));}catch(e){setError(e.message);}}
 async function edit(row=null){setError('');try{const schema=await api(`super-admin/${kind}/${row?row.id+'/':''}?form=1`);setModal({type:'edit',row,schema:schema.fields});}catch(e){setError(e.message);}}
 function changed(message='Đã lưu thay đổi.'){setModal(null);notify(message);refresh(v=>v+1);if(detail)api(`super-admin/${kind}/${detail.id}/`).then(setDetail).catch(e=>setError(e.message));}
 function tools(row){if(active==='0')return kind==='submissions'?<span className="muted">Chỉ xem</span>:<button onClick={()=>setModal({type:'restore',row})}>Khôi phục</button>;return <ActionMenu><button onClick={()=>show(row)}>Xem chi tiết</button>{kind!=='submissions'&&<button onClick={()=>edit(row)}>Chỉnh sửa</button>}{kind==='assignments'&&<button onClick={()=>setModal({type:'allocate',row})}>Giao nhiều lớp</button>}{kind==='submissions'&&<button onClick={()=>setModal({type:'status',row})}>Cập nhật trạng thái</button>}{kind==='retakes'&&row.values.status==='pending'&&<button onClick={()=>setModal({type:'review',row})}>Xét duyệt</button>}{kind==='accounts'&&<button onClick={()=>setModal({type:'password',row})}>Đặt lại mật khẩu</button>}{kind!=='submissions'&&<button onClick={()=>setModal({type:row.active?'archive':'restore',row})}>{row.active?'Khóa / Lưu trữ':'Khôi phục'}</button>}</ActionMenu>;}
 async function openShared(spec) {
   if (spec.type === "edit") {
     await edit(spec.id ? { id: spec.id } : null);
     return;
   }
   if (spec.type === "password") {
     const row = await run(() => api(`super-admin/accounts/${spec.id}/`));
     if (row) setModal({ ...spec, row });
     return;
   }
   setModal({ ...spec, row: spec.row || { id: spec.id, label: spec.label || "" } });
 }
 function updateAdminStatus(id, label) {
   setModal({type: "status", kind: "submissions", row: {id, label}});
 }
 const listTools = <button className="sa-history-trigger" type="button" onClick={() => setHistoryKind(kind)}>Lịch sử thay đổi</button>;
 let sharedContent;
 if (shared && ["courses", "shifts", "classes", "schedules"].includes(kind)) {
   sharedContent = <ClassManagement key={kind} kind={kind} user={user} notify={notify} listTools={listTools} />;
 } else if (shared && kind === "assignments") {
   sharedContent = <Homework user={user} notify={notify} refresh={version} open={openShared}
     listTools={<>{listTools}<button type="button" onClick={() => {setActive("0"); setShowArchived(true);}}>Lưu trữ</button></>}
     updateAdminStatus={updateAdminStatus} />;
 } else if (shared && kind === "submissions") {
   sharedContent = <SubmissionProgress refresh={version} notify={notify} listTools={listTools} updateAdminStatus={updateAdminStatus} />;
 } else if (shared && ["accounts", "grades"].includes(kind)) {
   sharedContent = renderRecords({ kind, user, run, notify, refresh:version, reload:() => refresh(v => v+1),
     open:openShared, listTools:<>{listTools}{kind === "grades" && <button type="button" onClick={() => {setActive("0"); setShowArchived(true);}}>Lưu trữ</button>}</> });
 }
 const columns = (result?.columns || []).filter(column => kind !== "rooms" || column.name !== "name").slice(0, 5);
 const branchFilterFields=<><label>Chi nhánh<select value={branch} onChange={e=>{setBranch(e.target.value);setPage(1);}}><option value="">Toàn hệ thống</option>{branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label><label>Hiển thị<select value={active} onChange={e=>{setActive(e.target.value);setPage(1);}}><option value="1">Đang hoạt động</option><option value="0">Đã khóa / Lưu trữ</option><option value="all">Tất cả</option></select></label></>;
 return <div className="app sa-app"><aside className={collapsed?'sidebar-collapsed':''}><div className="sidebar-logo">{!collapsed && <button type="button" className="logo logo-home" onClick={() => openFromOverview("overview")}>
   {(configuration?.center_name || "The Toeic Lab") === "The Toeic Lab" ? <>The <strong>Toeic</strong> Lab</> : configuration.center_name}
 </button>}<button className="sidebar-toggle" aria-label={collapsed?"Mở menu":"Thu gọn menu"} onClick={()=>collapse(!collapsed)}><SidebarIcon name="menu"/></button></div><nav className="sidebar-nav" aria-label="Chức năng Super Admin">
 {sidebarGroups.map(([title,items],index)=>{
   const isGroup=items.length>1;
   const isActive=items.some(([key])=>key===kind);
   const isExpanded=expandedGroups[title]??isActive;
   const submenuId=`sa-submenu-${index}`;
   return <div key={title} className="sidebar-menu-group sa-nav-group">
     <button type="button" className={`sidebar-parent ${isActive?'selected':''}`} title={title}
       aria-label={title} aria-expanded={isGroup?(!collapsed&&isExpanded):undefined}
       aria-controls={isGroup&&!collapsed&&isExpanded?submenuId:undefined}
       aria-current={!isGroup&&isActive?'page':undefined}
       onClick={()=>{
         if(!isGroup){openFromOverview(items[0][0]);return;}
         if(items[0][0]==='grades' && !isActive){navigate('grades');collapse(false);return;}
         if(collapsed){collapse(false);setExpandedGroups(v=>({...v,[title]:true}));}
         else setExpandedGroups(v=>({...v,[title]:!isExpanded}));
       }}>
       <span className="sidebar-icon"><SidebarIcon name={groupIcons[index]}/></span>
       {!collapsed&&<><span className="sidebar-label">{title}</span>{isGroup&&<span className={`sidebar-chevron${isExpanded?' is-expanded':''}`}><SidebarIcon name="chevron"/></span>}</>}
     </button>
     {isGroup&&!collapsed&&isExpanded&&<div id={submenuId} className="sidebar-submenu">
       {items.map(([key,text,icon])=><button type="button" key={key} title={text} aria-label={text} aria-current={kind===key?'page':undefined}
         className={`sidebar-child ${kind===key?'selected':''}`} onClick={()=>navigate(key)}>
         <span className="sidebar-child-icon"><SidebarIcon name={icon}/></span><span className="sidebar-child-label">{text}</span>
       </button>)}
     </div>}
   </div>;
 })}
 </nav><button className="logout" onClick={()=>{if(confirm('Bạn có chắc chắn đăng xuất?'))onLogout();}}><SidebarIcon name="logout"/>{!collapsed&&'Đăng xuất'}</button></aside>
 <main className={kind === "overview" ? "poster-home" : undefined}>
 <header className="sa-header">
   <h1>{labels[kind]}</h1>
   <div className="sa-identity">
     <div className="sa-identity-text"><b>{user.name}</b><small>Super Admin · Toàn hệ thống</small></div>
     <button type="button" className="avatar sa-profile-trigger" aria-label="Thông tin tài khoản"
       aria-haspopup="dialog" onClick={onOpenProfile}>
       {user.avatar ? <img src={user.avatar} alt="" /> : user.name?.trim().split(/\s+/).at(-1)?.[0]?.toUpperCase() || 'A'}
     </button>
   </div>
 </header>
 <div className="content sa-content">
 {(toast||profileToast)&&<div role="status" className="sa-toast">✓ {toast||profileToast}</div>}{error&&<div className="alert" role="alert">{error}<button onClick={()=>refresh(v=>v+1)}>Thử lại</button></div>}
 {kind==='overview'?renderWelcome():kind==='system-overview'?<SystemOverview version={version} open={openFromOverview}/>:kind==='configuration'?<Configuration saved={() => {changed(); run(reloadSite);}}/>:kind==='backup'?<Backup/>:kind==='summary'?<><div className="sa-tools">{listTools}</div><LearningData /></>:kind==='retake-check'?<RetakeReview />:kind==='logs'?<><div className="sa-tools"><label>Tìm người / thao tác<input value={q} onChange={e=>{setQ(e.target.value);setPage(1);}}/></label></div><section className="card tablewrap"><table><thead><tr><th>Thời gian</th><th>Người thực hiện</th><th>Thao tác</th><th>Dữ liệu</th><th>Chi tiết</th></tr></thead><tbody>{result?.rows.map(r=><tr key={r.id}><td>{date(r.created_at)}</td><td>{r.actor}</td><td>{r.action}</td><td>{r.entity} #{r.object_id}</td><td><details><summary>Xem lịch sử</summary><pre>{JSON.stringify(r.detail,null,2)}</pre></details></td></tr>)}</tbody></table></section><Pagination page={page} total={result?.total||0} size={20} change={setPage}/></>:sharedContent || (detail?<>
 <button onClick={()=>setDetail(null)}>← Quay lại danh sách</button><section className="card sa-detail"><div className="cardhead"><h2>{detail.label}</h2>{tools(detail)}</div>{detail.status&&<p>Trạng thái: <b>{detail.status}</b></p>}
 <dl>{Object.entries(detail.values).filter(([key])=>!['is_superuser','is_staff','user_permissions','groups'].includes(key)).map(([key,value])=><React.Fragment key={key}><dt>{result?.columns?.find(f=>f.name===key)?.label||fieldLabels[key]||detail.field_labels?.[key]||key}</dt><dd>{detail.labels[key]||display(value)}</dd></React.Fragment>)}
  {initialPassword && <><dt>Mật khẩu lần đầu</dt><dd><code>{initialPassword}</code></dd></>}
 </dl>
 {detail.links?.length>0&&<><h3>Dữ liệu liên quan</h3><div className="sa-links">{detail.links.map((link,i)=><button key={i} onClick={()=>navigate(link.kind,link.id,link.relation?link:null)}>{link.label} →</button>)}</div></>}
 {detail.files&&<FileViewer files={detail.files}/>} {kind==='assignments'&&<UploadAssignment id={detail.id} saved={()=>changed('Đã cập nhật tệp đề bài.')}/>}
 {detail.history?.length>0&&<History rows={detail.history} title="Lịch sử điểm"/>}<History rows={detail.audit||[]} title="Lịch sử quản trị"/>
 </section></>:(
   <section className="card sa-table" aria-label={labels[kind]}>
     <div className="sa-list-toolbar">
       <div className="sa-list-search">
         {kind === "assignments" ? (
           <AssignmentSearch value={assignmentQuery} onChange={setAssignmentQuery} onSearch={value => {
             setQ(value);
             setPage(1);
             repeatAssignmentSearch(v => v + 1);
           }} />
         ) : (
           <input type="search" aria-label="Tìm kiếm dữ liệu" placeholder="Tìm theo mã, tên hoặc nội dung…"
             value={q} onChange={event => {setQ(event.target.value); setPage(1);}} />
         )}
         <FilterButton open={filtersOpen} onToggle={() => setFiltersOpen(value => !value)}
           controls="sa-filter-panel" activeCount={(branch ? 1 : 0) + (active !== "1" ? 1 : 0)} />
       </div>
       <div className="sa-list-actions">
         {showArchived && sharedKinds.includes(kind) && <button type="button" onClick={() => navigate(kind)}>Quay lại danh sách</button>}
         {listTools}
         <button type="button" onClick={() => refresh(v => v + 1)}>Tải lại</button>
         <button type="button" onClick={() => {
           const params = new URLSearchParams({format: "csv", branch, active, q});
           downloadApi(`super-admin/${kind}/?${params}`, null, "GET").catch(error => setError(error.message));
         }}>Xuất CSV</button>
         {result?.can_create && <button type="button" className="primary" onClick={() => edit()}>＋ Thêm mới</button>}
       </div>
     </div>
     {filtersOpen && <div id="sa-filter-panel" role="region" aria-label="Bộ lọc" className="filter-panel">
       {branchFilterFields}
       <button type="button" onClick={() => {setBranch(""); setActive("1"); setPage(1);}}>Xóa bộ lọc</button>
     </div>}
     {relation && <p className="sa-relation">Đang lọc dữ liệu liên quan <button type="button" onClick={() => setRelation(null)}>Bỏ lọc</button></p>}
     <div className="tablewrap">
       <table>
         <thead><tr>
           <th scope="col">{kind === "rooms" ? "Phòng học" : "Mã / Nội dung"}</th>
           {columns.map(column => <th scope="col" key={column.name}>{column.label}</th>)}
           <th scope="col">Trạng thái</th><th scope="col">Thao tác</th>
         </tr></thead>
         <tbody>{result?.rows.map(row => <tr key={row.id}>
           <td><b>{row.label}</b></td>
           {columns.map(column => <td key={column.name}>{row.labels[column.name]?.slice(0, 130)}</td>)}
           <td><span className={`sa-state${row.active ? " is-active" : ""}`}>{row.status || (row.active ? "Đang hoạt động" : "Đã lưu trữ")}</span></td>
           <td>{tools(row)}</td>
         </tr>)}</tbody>
       </table>
     </div>
     {!result ? <p role="status" className="sa-empty">Đang tải dữ liệu…</p> : !result.rows.length && <p className="sa-empty">Không có dữ liệu phù hợp.</p>}
     <Pagination page={page} total={result?.total || 0} change={setPage} />
   </section>
 ))}
 </div><footer>{configuration?.center_name||'The Toeic Lab'}{configuration?.support_email&&` · ${configuration.support_email}`}{configuration?.support_phone&&` · ${configuration.support_phone}`}</footer></main>
 {historyKind && <ResourceHistory kind={historyKind} close={() => setHistoryKind(null)} />}
 {modal && ['grade-entry','grade-single-add'].includes(modal.type) && <Modal title="Quản lý điểm" close={() => setModal(null)}>
   {modal.type === 'grade-entry' ? <GradeEntry admin notify={notify} done={() => changed()} /> : <GradeSingleAdd admin notify={notify} done={() => changed()} />}
 </Modal>}
 {modal&&!['grade-entry','grade-single-add'].includes(modal.type)&&(modal.type==='allocate'?<AllocateAssignment id={modal.row.id} close={()=>setModal(null)} saved={changed}/>:modal.type==='edit'?<Editor kind={kind} modal={modal} close={()=>setModal(null)} saved={changed} rememberInitialPassword={rememberInitialPassword}/>:<ActionForm kind={modal.kind || kind} modal={modal} close={()=>setModal(null)} saved={changed}/>)}
 </div>;
}
const auditLabels = {
  create: "Tạo mới", sa_create: "Tạo mới", update: "Chỉnh sửa", sa_save: "Lưu thay đổi",
  delete: "Xóa", hard_delete: "Xóa lớp", hard_delete_session: "Xóa buổi học",
  archive: "Lưu trữ", restore: "Khôi phục", sa_archive: "Lưu trữ", sa_restore: "Khôi phục",
  enroll: "Thêm học viên", leave: "Học viên rời lớp", replace: "Thay học viên",
  sa_password: "Đặt lại mật khẩu", sa_status: "Đổi trạng thái bài nộp", bulk_create: "Nhập hàng loạt",
  assign_homework: "Giao bài tập", edit_homework: "Chỉnh sửa bài tập", sa_allocate: "Giao thêm lớp",
  archive_session: "Ẩn buổi học", restore_session: "Khôi phục buổi học",
  update_submission: "Cập nhật bài nộp", review: "Xét duyệt học lại",
};

function AuditDetails({detail = {}}) {
  const {before = {}, after = {}, reason, note, ...context} = detail;
  const fields = [...new Set([...Object.keys(before || {}), ...Object.keys(after || {})])]
    .filter(field => !["updated_at", "last_login"].includes(field)
      && JSON.stringify(before?.[field]) !== JSON.stringify(after?.[field]));
  const value = item => item && typeof item === "object" ? JSON.stringify(item) : display(item);
  return <div className="sa-audit-detail">
    {!!fields.length && <dl>{fields.map(field => <React.Fragment key={field}>
      <dt>{fieldLabels[field] || field}</dt>
      <dd>{value(before?.[field])} → {value(after?.[field])}</dd>
    </React.Fragment>)}</dl>}
    {!!Object.keys(context).length && <pre>{JSON.stringify(context, null, 2)}</pre>}
    {!fields.length && !Object.keys(context).length && <p className="muted">Nhật ký chỉ ghi nhận thao tác này.</p>}
  </div>;
}

function ResourceHistory({kind, close}) {
 const [page,setPage] = useState(1), [result,setResult] = useState(null), [error,setError] = useState("");
 useEffect(() => {
   let current = true;
   setError("");
   setResult(null);
   api(`super-admin/logs/?resource=${encodeURIComponent(kind)}&page=${page}`)
     .then(data => { if (current) setResult(data); })
     .catch(error => { if (current) setError(error.message); });
   return () => { current = false; };
 }, [kind, page]);
 return <Modal title={`Lịch sử thay đổi · ${labels[kind]}`} close={close}>
   {error ? <p role="alert" className="alert">{error}</p> : !result ? <p>Đang tải lịch sử…</p> : !result.rows.length ? <p>Chưa có thay đổi được ghi nhận.</p> : <>
     <div className="tablewrap"><table><thead><tr><th>Thời gian</th><th>Người thực hiện</th><th>Thay đổi</th><th>Lý do</th></tr></thead>
       <tbody>{result.rows.map(entry => <tr key={entry.id}>
         <td>{date(entry.created_at)}</td><td>{entry.actor}</td>
         <td><details><summary>{auditLabels[entry.action] || entry.action} · #{entry.object_id}</summary>
           <AuditDetails detail={entry.detail} />
         </details></td>
         <td>{entry.detail?.reason || entry.detail?.note || "—"}</td>
       </tr>)}</tbody>
     </table></div>
     <Pagination page={page} total={result.total} size={20} change={setPage}/>
   </>}
 </Modal>;
}

function Pagination({page,total,change,size=10}){return <div className="pagination"><span>Tổng {total} bản ghi · Trang {page}/{Math.max(1,Math.ceil(total/size))}</span><div><button disabled={page<=1} onClick={()=>change(page-1)}>‹</button><button disabled={page*size>=total} onClick={()=>change(page+1)}>›</button></div></div>;}
function SystemOverview({ version, open }) {
  const [counts, setCounts] = useState(null);
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);

  useEffect(() => {
    let current = true;
    setError("");
    api("super-admin/overview/")
      .then(({ resources }) => {
        if (current) setCounts(Object.fromEntries(resources.map(({ key, count }) => [key, count])));
      })
      .catch(error => { if (current) setError(error.message); });
    return () => { current = false; };
  }, [attempt, version]);

  return <div className="sa-system-overview">
    {error ? <div className="alert" role="alert">{error}
      <button type="button" onClick={() => retry(value => value + 1)}>Thử lại</button>
    </div> : !counts && <p className="muted" role="status">Đang tải số liệu toàn hệ thống…</p>}
    <div className="sa-overview-grid">
      {groups.map(([title, items], index) => <section className="card sa-overview-group" key={title}>
        <h2><SidebarIcon name={groupIcons[index]} />{title}</h2>
        <ul>{items.map(([key, label]) => <li key={key}>
          <button className="sa-overview-link" type="button" onClick={() => open(key)}>
            <span>{label}</span>
            {counts?.[key] !== undefined && <strong className="sa-overview-count">{overviewNumber.format(counts[key])}</strong>}
            <SidebarIcon name="chevron" />
          </button>
        </li>)}</ul>
      </section>)}
    </div>
  </div>;
}
function History({rows,title}){return <section className="sa-history"><h3>{title}</h3>{!rows.length?<p className="muted">Chưa có lịch sử.</p>:rows.map((r,i)=><details key={i}><summary>{date(r.created_at)} · {r.actor} · {r.action||'Cập nhật điểm'}</summary><pre>{JSON.stringify(r.detail||{before:r.before,after:r.after},null,2)}</pre></details>)}</section>;}
function Editor({kind,modal,close,saved,rememberInitialPassword}) {
 const needsReason = kind !== 'accounts' || !!modal.row;
 const [values,setValues]=useState(Object.fromEntries(modal.schema.map(f=>[f.name,f.value]))),[reason,setReason]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function submit(e){
  e.preventDefault();setBusy(true);setError('');
  try{
   const payload={...values,reason};
   modal.schema.filter(f=>f.type==='datetime-local'&&payload[f.name]).forEach(f=>{payload[f.name]=new Date(payload[f.name]+'+07:00').toISOString();});
   const result=await api(`super-admin/${kind}/${modal.row?modal.row.id+'/':''}`,payload,modal.row?'PATCH':'POST');
   if(kind==='accounts' && !modal.row) rememberInitialPassword(result, payload.password);
   saved();
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 return <Modal title={`${modal.row?'Chỉnh sửa':'Thêm mới'} ${labels[kind]}`} close={()=>!busy&&close()}><form onSubmit={submit}>{error&&<p className="alert" role="alert">{error}</p>}<div className="formgrid">{modal.schema.map(f=><label key={f.name}>{f.label}{f.required&&' *'}{f.type==='select'?<select aria-label={f.label} multiple={f.multiple} required={f.required} value={values[f.name]} onChange={e=>setValues(v=>({...v,[f.name]:f.multiple?[...e.target.selectedOptions].map(o=>o.value):e.target.value}))}>{!f.multiple&&<option value="">Chọn…</option>}{f.choices.map(c=><option key={c.value} value={c.value}>{c.label}</option>)}</select>:f.type==='textarea'?<textarea aria-label={f.label} required={f.required} maxLength={f.max_length||undefined} value={values[f.name]} onChange={e=>setValues(v=>({...v,[f.name]:e.target.value}))}/>:<input aria-label={f.label} type={f.type} step={f.type==='number'?'any':undefined} required={f.required} maxLength={f.max_length||undefined} checked={f.type==='checkbox'?!!values[f.name]:undefined} value={f.type==='checkbox'?undefined:values[f.name]} onChange={e=>setValues(v=>({...v,[f.name]:f.type==='checkbox'?e.target.checked:e.target.value}))}/>}</label>)}</div>{needsReason&&<label>Lý do thay đổi *<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label>}<p className="muted">Thay đổi được lưu vào dữ liệu dùng chung và có lịch sử.</p><div className="formfooter"><button type="button" disabled={busy} onClick={close}>Hủy</button><button className="primary" disabled={busy}>{busy?'Đang lưu…':'Lưu thay đổi'}</button></div></form></Modal>;
}
function ActionForm({kind,modal,close,saved}) {
 const [reason,setReason]=useState(''),[value,setValue]=useState(modal.type==='review'?'approved':modal.type==='status'?'valid':''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const title={status:'Cập nhật trạng thái bài nộp',review:'Xét duyệt học lại',password:'Đặt lại mật khẩu',archive:'Khóa / Lưu trữ',restore:'Khôi phục'}[modal.type];
 async function submit(e){e.preventDefault();setBusy(true);setError('');try{await api(`super-admin/${kind}/${modal.row.id}/`,{_action:modal.type,status:value,password:modal.type==='password'?value:undefined,reason},'PATCH');saved();}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <Modal title={title} close={()=>!busy&&close()}><form onSubmit={submit}><p>{modal.row.label}</p>{error&&<p className="alert" role="alert">{error}</p>}{['status','review'].includes(modal.type)&&<label>Kết quả<select aria-label="Kết quả" value={value} onChange={e=>setValue(e.target.value)}>{(modal.type==='status'?[['valid','Công nhận / tính theo thời điểm nộp'],['invalid','Không hợp lệ'],['late','Nộp muộn']]:[['approved','Đồng ý'],['rejected','Từ chối']]).map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>}{modal.type==='password'&&<label>Mật khẩu tạm thời *<input type="password" minLength={10} required value={value} onChange={e=>setValue(e.target.value)} autoComplete="new-password"/>{modal.row.values?.role && modal.row.values.role !== 'SA' && <small>Người dùng phải đổi mật khẩu ở lần đăng nhập tiếp theo.</small>}</label>}<label>Lý do *<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label><p className="muted">Giữ lại lịch sử. Không xóa vĩnh viễn hoặc thay thời điểm nộp bài.</p><div className="formfooter"><button type="button" disabled={busy} onClick={close}>Hủy</button><button className="primary" disabled={busy}>{busy?'Đang lưu…':'Xác nhận'}</button></div></form></Modal>;
}
function FileViewer({files}){const [file,select]=useState(files[0]||null);return <section><h3>Tệp đính kèm</h3>{!files.length?<p>Không có tệp. Bài nộp có thể được nhập trực tiếp.</p>:<><div className="sa-links">{files.map(f=><button key={f.id} onClick={()=>select(f)}>{f.name}</button>)}</div>{file&&<><p><a href={`/api/files/${file.id}/`}>Tải xuống {file.name}</a></p>{/\.(pdf|png|jpe?g)$/i.test(file.name)?<iframe className="sa-preview" src={`/api/files/${file.id}/preview/`} title={file.name}/>:<p>Tệp Word: tải xuống để mở xem.</p>}</>}</>}</section>;}
function UploadAssignment({id,saved}){const [files,setFiles]=useState([]),[reason,setReason]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);return <form onSubmit={async e=>{e.preventDefault();setBusy(true);setError('');try{const form=new FormData();form.append('reason',reason);files.forEach(f=>form.append('files',f));await api(`super-admin/assignments/${id}/files/`,form);setFiles([]);setReason('');e.target.reset();saved();}catch(e){setError(e.message);}finally{setBusy(false);}}}><h3>Thêm tài liệu đề bài</h3>{error&&<p className="alert">{error}</p>}<label>Tệp đề bài<input required type="file" multiple accept=".pdf,.docx,.jpg,.jpeg,.png" onChange={e=>setFiles([...e.target.files])}/></label><label>Lý do tải tệp<input required value={reason} onChange={e=>setReason(e.target.value)}/></label><button disabled={busy||!files.length}>Tải tài liệu</button></form>;}
function Configuration({saved}){const [values,setValues]=useState(null),[reason,setReason]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);useEffect(()=>{api('super-admin/configuration/').then(r=>setValues(r.values)).catch(e=>setError(e.message));},[]);return <section className="card sa-detail"><h2>Cấu hình hệ thống</h2>{error&&<p className="alert" role="alert">{error}</p>}{values&&<form onSubmit={async e=>{e.preventDefault();setBusy(true);try{await api('super-admin/configuration/',{...values,reason});setReason('');saved();}catch(e){setError(e.message);}finally{setBusy(false);}}}>{[['center_name','Tên trung tâm'],['support_email','Email hỗ trợ'],['support_phone','Điện thoại hỗ trợ'],['announcement','Thông báo chung']].map(([key,label])=><label key={key}>{label}<input required={key==='center_name'} type={key==='support_email'?'email':'text'} maxLength={key==='announcement'?1000:150} value={values[key]} onChange={e=>setValues(v=>({...v,[key]:e.target.value}))}/></label>)}<label>Lý do thay đổi *<textarea required value={reason} onChange={e=>setReason(e.target.value)}/></label><button className="primary" disabled={busy}>Lưu cấu hình</button></form>}</section>;}
function Backup(){const [reason,setReason]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);return <section className="card sa-detail"><h2>Sao lưu dữ liệu</h2><p>Tải bản ZIP gồm dữ liệu nghiệp vụ và tệp bài làm, đề bài, avatar, minh chứng. Bản sao lưu có dữ liệu cá nhân; lưu ở nơi riêng tư.</p><p>Trong lúc tạo bản sao lưu, các thao tác ghi tạm dừng. Không gồm khóa bí mật, cấu hình máy chủ hay phiên đăng nhập. Khôi phục cần kiểm tra trên môi trường thử trước.</p>{error&&<p className="alert" role="alert">{error}</p>}{done&&<p role="status">Đã tải bản sao lưu. Hãy giữ tệp ở nơi an toàn.</p>}<form onSubmit={async e=>{e.preventDefault();setBusy(true);setError('');setDone(false);try{await downloadApi('super-admin/backup/',{reason});setDone(true);}catch(e){setError(e.message);}finally{setBusy(false);}}}><label>Lý do sao lưu *<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label><button className="primary" disabled={busy}>{busy?'Đang tạo bản sao lưu…':'Tạo và tải bản sao lưu'}</button></form></section>;}

function AllocateAssignment({id,close,saved}){
 const [classes,setClasses]=useState(null),[selected,select]=useState({}),[reason,setReason]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{api(`super-admin/assignments/${id}/allocate/`).then(r=>setClasses(r.classes)).catch(e=>setError(e.message));},[id]);
 function change(id,key,value){select(v=>({...v,[id]:{...v[id],[key]:value}}));}
 return <Modal title="Giao bài tập cho nhiều lớp" close={()=>!busy&&close()}><form onSubmit={async e=>{e.preventDefault();setBusy(true);setError('');try{await api(`super-admin/assignments/${id}/allocate/`,{reason,classes:Object.entries(selected).map(([classroom,v])=>({classroom:Number(classroom),session:v.session,deadline:v.deadline?new Date(v.deadline+'+07:00').toISOString():''}))});saved('Đã giao bài cho các lớp.');}catch(e){setError(e.message);}finally{setBusy(false);}}}>
 {error&&<p className="alert" role="alert">{error}</p>}{classes===null?<p>Đang tải lớp…</p>:!classes.length?<p>Không có lớp phù hợp chưa được giao bài. Các lớp phải do giáo viên của bài tập phụ trách.</p>:classes.map(c=><section key={c.id}><label className="checkrow"><input type="checkbox" checked={!!selected[c.id]} onChange={e=>{if(e.target.checked)select(v=>({...v,[c.id]:{}}));else select(v=>{const next={...v};delete next[c.id];return next;});}}/>{c.label}</label>{selected[c.id]&&<div className="formgrid"><label>Buổi học · {c.label}<select required value={selected[c.id].session||''} onChange={e=>change(c.id,'session',e.target.value)}><option value="">Chọn buổi học</option>{c.sessions.map(s=><option key={s.id} value={s.id}>{s.label}</option>)}</select></label><label>Hạn nộp · {c.label}<input type="datetime-local" required value={selected[c.id].deadline||''} onChange={e=>change(c.id,'deadline',e.target.value)}/></label></div>}</section>)}
 <label>Lý do giao bài *<textarea required value={reason} onChange={e=>setReason(e.target.value)}/></label><div className="formfooter"><button type="button" disabled={busy} onClick={close}>Hủy</button><button className="primary" disabled={busy||!Object.keys(selected).length}>Xác nhận giao bài</button></div></form></Modal>;
}
