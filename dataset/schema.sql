-- Sample legacy order-to-cash database (see generate.py). No keys or constraints are declared,
-- on purpose: like many old ERP databases, the links only exist in the data.
create schema erp;
create table erp.acct (acct_no varchar(8), acct_nm varchar(60), prnt_no varchar(8), rgn char(2), seg char(2),
  crlim_c bigint, opn_dt integer, sts char(1));
create table erp.loc (loc_id integer, acct_no varchar(8), ltyp char(1), cty varchar(30), st char(2), zip5 char(5));
create table erp.itm (itm_no varchar(10), dsc varchar(40), cls char(2), uom char(2), pk_qty integer,
  lst_prc numeric(9,2), act_fl char(1));
create table erp.oh (doc integer, bt varchar(8), st_loc integer, odt integer, chnl char(1), sts char(1),
  pro varchar(8), tot_c bigint);
create table erp.ol (doc integer, ln smallint, itm varchar(10), oq integer, sq integer, up numeric(9,2),
  dpct numeric(4,1));
create table erp.shp (shp_no varchar(10), doc integer, whs char(2), sdt integer, carr varchar(4), wt numeric(8,1),
  frt_c integer);
create table erp.ar (ar_no integer, typ char(2), shp_no varchar(10), bt varchar(8), adt integer, amt_c bigint,
  due integer, pdt integer, ref_ar integer);
create table erp.cd (tbl varchar(10), fld varchar(10), cd varchar(4), dsc varchar(40));
