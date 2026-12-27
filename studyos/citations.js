// Pure offline formatters for StudyOS source fields. No dynamic source code or HTML input.
function renderReferences(rows,style,locators) {
    const apa = style === "APA 7", mla = style === "MLA 9";
    const clean = s => String(s || "").trim().replace(/\s+/g," ");
    const esc = s => clean(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
    const dot = s => !s ? "" : /[.!?](<\/i>)?$/.test(s) ? s : s+".";
    const join = (a,sep) => a.filter(Boolean).join(sep||" ");
    const ital = s => s ? "<i>"+s+"</i>" : "";
    const short = t => clean(t).split(" ").slice(0,6).join(" ");
    const months = ["January","February","March","April","May","June","July","August","September","October","November","December"];
    function dateText(value,form) {
        let m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(value||"");
        if (!m || Number(m[2])<1 || Number(m[2])>12) return esc(value);
        let month = months[Number(m[2])-1];
        let abbr = month.length<=4 ? month : month.slice(0,month==="September"?4:3)+".";
        if (form==="APA") return m[1]+", "+month+" "+Number(m[3]);
        if (form==="MLA") return Number(m[3])+" "+abbr+" "+m[1];
        return abbr+" "+Number(m[3])+", "+m[1];
    }
    function person(raw) {
        raw = clean(raw);
        if (/^\{.+\}$/.test(raw)) {
            const org = esc(raw.slice(1,-1));
            return {family:org,apa:org,inv:org,forward:org,initial:org};
        }
        let a = raw.split(",").map(clean), family, given;
        if (a.length>1) { family=a[0]; given=a.slice(1).join(" "); }
        else { a=raw.split(" "); family=a.pop(); given=a.join(" "); }
        family=esc(family);
        const initials = esc(given.split(/\s+/).filter(Boolean).map(n=>n.split("-").map(v=>v?v[0].toUpperCase()+".":"").join("-")).join(" "));
        return {family:family,apa:join([family,initials],", "),inv:join([family,esc(given)],", "),
                forward:join([esc(given),family]),initial:join([initials,family])};
    }
    function nameLine(p) {
        if (!p.length) return "";
        if (apa) {
            let names=p.map(x=>x.apa);
            if (names.length>20) return names.slice(0,19).join(", ")+", … "+names[names.length-1];
            return names.length===1 ? names[0] : names.slice(0,-1).join(", ")+", &amp; "+names[names.length-1];
        }
        if (mla) return p[0].inv + (p.length>2?", et al.":p.length===2?", and "+p[1].forward:"");
        if (p.length>6) return p[0].initial+" et al.";
        let names=p.map(v=>v.initial);
        return names.length===1 ? names[0] : names.slice(0,-1).join(", ")+(names.length>2?", and ":" and ")+names[names.length-1];
    }
    const list = rows.map((r,i)=>{
        let p = clean(r.author).split(";").filter(clean).map(person);
        let year = esc(r.year || clean(r.published).slice(0,4));
        let title = esc(r.title) || "Untitled";
        let author = p.length ? p[0].family+(p.length>2?" et al.":p.length===2?(apa?" &amp; ":" and ")+p[1].family:""):"";
        return {r:r,p:p,year:year,title:title,author:author,
                key:((p.length?nameLine(p):title)+" "+(apa?year:"")+" "+title).toLowerCase(), i:i};
    });
    if (apa || mla) list.sort((a,b)=>a.key.localeCompare(b.key));
    return list.map((x,index)=>{
        let r=x.r, title=x.title, p=x.p, y=x.year, auth=nameLine(p);
        let book=r.source_type==="Book", journal=r.source_type==="Journal article", web=!book && !journal;
        let pub=esc(r.publisher), site=esc(r.site)||pub, journalName=esc(r.journal);
        let doi=clean(r.doi).replace(/^(doi:\s*|https?:\/\/(dx\.)?doi\.org\/)/i,"");
        let link=doi?"https://doi.org/"+esc(doi):esc(r.url);
        let pages=esc(r.pages).replace(/^pp?\.\s*/i,"").replace(/(\d)\s*-\s*(\d)/g,"$1–$2");
        let volume=esc(r.volume_issue),issue="";
        let parts=/^([^,(]+?)\s*(?:\(([^)]+)\)|,\s*(.+))$/.exec(volume);
        if (parts) {volume=parts[1];issue=parts[2]||parts[3];}
        let loc=esc(locators[String(r.id)]).replace(/^pp?\.\s*/i,"");
        let pageLabel=t=>!t?"":(/[–,\-]/.test(t)?"pp. ":"p. ")+t;
        let number=index+1, ref="", cite="", warnings=[];
        if (!y) warnings.push("year");
        if (!p.length) warnings.push("author or organization");
        if (journal && !journalName) warnings.push("journal");
        if (book && !pub) warnings.push("publisher");
        if (web && !link) warnings.push("URL");
        if (apa) {
            let same=list.filter(other=>x.author && x.author===other.author && y===other.year);
            let suffix=same.length>1?(y?"":"-")+String.fromCharCode(97+same.indexOf(x)):"";
            let when=(y||"n.d.")+suffix;
            let longDate=web && r.published ? dateText(r.published,"APA").replace(/^\d{4}/,when):when;
            let name=journal?title:ital(title);
            let lead=auth?join([dot(auth),"("+longDate+").",dot(name)]):join([dot(name),"("+longDate+")."]);
            let container=journal?join([ital(journalName),ital(volume)+(issue?"("+issue+")":""),pages],", "):book?pub:site;
            if (!journal && container===auth) container="";
            ref=join([lead,dot(container),link]);
            cite="("+join([x.author||(journal?"“"+short(title)+"”":ital(short(title))),when,pageLabel(loc)],", ")+")";
        } else if (mla) {
            let name=book?dot(ital(title)):"“"+dot(title)+"”";
            let middle=journal?[ital(journalName),volume?"vol. "+volume:"",issue?"no. "+issue:"",y,pageLabel(pages)]:
                         book?[pub,y]:[ital(site),pub===site?"":pub,r.published?dateText(r.published,"MLA"):y];
            let access=web && r.accessed?"Accessed "+dateText(r.accessed,"MLA")+".":"";
            ref=join([dot(auth),name,dot(join(middle.concat([link]),", ")),access]);
            let nameKey=book?ital(short(title)):"“"+short(title)+"”";
            let multiple=x.author && list.filter(o=>o.author===x.author).length>1;
            cite="("+join([x.author?x.author+(multiple?", "+nameKey:""):nameKey,loc])+")";
        } else {
            let head=auth?auth+",":"";
            let name=book?dot(ital(title)):"“"+title.replace(/[.,]$/,"")+",”";
            let body=journal?[ital(journalName),volume?"vol. "+volume:"",issue?"no. "+issue:"",pageLabel(pages),y]:
                      book?[pub,y]:[ital(site),r.published?dateText(r.published,"IEEE"):y];
            let core=join([head,name,join(body,", ")]);
            let tail=doi?"doi: "+esc(doi)+".":link?join([r.accessed?"Accessed: "+dateText(r.accessed,"IEEE")+".":"","[Online]. Available: "+link]):"";
            ref="["+number+"] "+join([dot(core),tail]);
            cite="["+number+(loc?", "+pageLabel(loc):"")+"]";
        }
        return {id:r.id,reference:ref,citation:cite,missing:warnings};
    });
}