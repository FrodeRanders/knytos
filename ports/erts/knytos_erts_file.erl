%% SPDX-License-Identifier: Apache-2.0
%% Read-only authenticated image adapter. Each descriptor retains one cursor
%% process/monitor and immutable bytes; this is not a Unix descriptor namespace.
-module(knytos_erts_file).
-include("file.hrl").
-export([open/2, close/1, read/2, read_line/1, pread/2, pread/3,
         pwrite/2, ipread_s32bu_p32bu/3, position/2, read_handle_info/2,
         read_file/1, list_dir/1, list_dir_all/1, read_file_info/1, read_file_info/2,
         read_link_info/1, read_link_info/2, get_cwd/0, get_cwd/1,
         write/2, pwrite/3, write_file/2, set_cwd/1, delete/1, rename/2,
         make_dir/1, del_dir/1, altname/1, write_file_info/2, write_file_info/3,
         read_link/1, read_link_all/1, make_link/2, make_symlink/2, copy/3,
         advise/4, allocate/3, datasync/1, sync/1, truncate/1]).

read_file(Name) -> image({read_file,name(Name)}).
list_dir(Name) -> image({list_dir,name(Name)}).
list_dir_all(Name) -> list_dir(Name).
read_file_info(Name) -> image({read_file_info,name(Name)}).
read_file_info(Name, []) -> read_file_info(Name);
read_file_info(_, _) -> {error,enotsup}.
read_link_info(Name) -> read_file_info(Name).
read_link_info(Name, Opts) -> read_file_info(Name, Opts).
get_cwd() -> image({get_cwd,[]}).
get_cwd(_) -> {error,enotsup}.

image(Request) -> erl_prim_loader:knytos_image_request(Request).
name(Name) when is_binary(Name) ->
    case unicode:characters_to_list(Name) of
        List when is_list(List) -> List;
        _ -> invalid_name
    end;
name(Name) -> Name.

open(Name, Modes) when is_list(Modes) ->
    case lists:any(fun(M) -> lists:member(M,[write,append,exclusive]) end,Modes) of
        true -> {error,erofs};
        false ->
            %% As in OTP's raw provider, absence of write modes defaults to read.
            case lists:all(fun read_mode/1,Modes) of
                false -> {error,enotsup};
                true -> open_read(Name)
            end
    end;
open(_, _) -> {error,badarg}.

read_mode(read) -> true;
read_mode(raw) -> true;
read_mode(binary) -> true;
read_mode({read_ahead,N}) when is_integer(N), N >= 0 -> true;
read_mode(read_ahead) -> true;
read_mode(_) -> false.

open_read(Name) ->
    %% Bytes and metadata are captured from one immutable image episode.
    case image({open,name(Name)}) of
        {error,_}=Error -> Error;
        {ok,Bin,Info} ->
            Owner = self(),
            Token = make_ref(),
            {Pid,Mref} = spawn_monitor(fun() ->
                OwnerRef = monitor(process,Owner),
                Owner ! {Token,self(),ready},
                cursor(Owner,OwnerRef,Token,Bin,Info,0)
            end),
            receive
                {Token,Pid,ready} ->
                    {ok,#file_descriptor{module=?MODULE,data={Pid,Token,Owner,Mref}}};
                {'DOWN',Mref,process,Pid,_} -> {error,terminated}
            end
    end.

read(Fd, N) -> call(Fd,{read,N}).
read_line(_) -> {error,enotsup}.
pread(_, _) -> {error,enotsup}.
pwrite(_, _) -> {error,erofs}.
ipread_s32bu_p32bu(_, _, _) -> {error,enotsup}.
pread(Fd, At, N) -> call(Fd,{pread,At,N}).
position(Fd, At) -> call(Fd,{position,At}).
read_handle_info(Fd, Opts) -> call(Fd,{info,Opts}).
close(Fd) -> call(Fd,close).

call(#file_descriptor{module=?MODULE,data={Pid,Token,Owner,Mref}}, Request)
  when Owner =:= self() ->
    case is_process_alive(Pid) of
        false -> {error,terminated};
        true ->
            Ref = make_ref(),
            Pid ! {Owner,Token,Ref,Request},
            receive
                {Pid,Ref,Reply} when Request =/= close -> Reply;
                {Pid,Ref,ok} ->
                    %% Close consumes the live cursor episode; wait for its
                    %% exact monitor before reporting completion. No retry.
                    receive
                        {'DOWN',Mref,process,Pid,normal} -> ok;
                        {'DOWN',Mref,process,Pid,_} -> {error,terminated}
                    end;
                {'DOWN',Mref,process,Pid,_} -> {error,terminated}
            end
    end;
call(#file_descriptor{module=?MODULE}, _) -> {error,not_owner};
call(_, _) -> {error,badarg}.

cursor(Owner,Mref,Token,Bin,Info,Pos) ->
    receive
        {Owner,Token,Ref,close} -> Owner ! {self(),Ref,ok};
        {Owner,Token,Ref,Request} ->
            {Reply,Next} = operation(Request,Bin,Info,Pos),
            Owner ! {self(),Ref,Reply},
            cursor(Owner,Mref,Token,Bin,Info,Next);
        {'DOWN',Mref,process,Owner,_} -> ok;
        _ -> cursor(Owner,Mref,Token,Bin,Info,Pos)
    end.

operation({read,N}, Bin, _, Pos) when is_integer(N), N >= 0 ->
    case take(Bin,Pos,N) of
        {ok,Part}=Reply -> {Reply,Pos+byte_size(Part)};
        eof -> {eof,Pos}
    end;
operation({pread,At,N}, Bin, _, Pos) when is_integer(N), N >= 0 ->
    case seek(At,Pos,byte_size(Bin)) of
        {ok,Offset} -> {take(Bin,Offset,N),Pos};
        Error -> {Error,Pos}
    end;
operation({position,At}, Bin, _, Pos) ->
    case seek(At,Pos,byte_size(Bin)) of
        {ok,Next}=Reply -> {Reply,Next};
        Error -> {Error,Pos}
    end;
operation({info,[]}, _, Info, Pos) -> {{ok,Info},Pos};
operation({info,_}, _, _, Pos) -> {{error,enotsup},Pos};
operation(_, _, _, Pos) -> {{error,badarg},Pos}.

take(_, _, 0) -> {ok,<<>>};
take(Bin, Pos, _) when Pos >= byte_size(Bin) -> eof;
take(Bin, Pos, N) -> {ok,binary:part(Bin,Pos,min(N,byte_size(Bin)-Pos))}.

seek(bof, Pos, Size) -> seek({bof,0},Pos,Size);
seek(cur, Pos, Size) -> seek({cur,0},Pos,Size);
seek(eof, Pos, Size) -> seek({eof,0},Pos,Size);
seek(N, Pos, Size) when is_integer(N) -> seek({bof,N},Pos,Size);
seek({Base,N}, Pos, Size) when is_integer(N) ->
    Start = case Base of bof -> 0; cur -> Pos; eof -> Size; _ -> invalid end,
    case is_integer(Start) andalso Start + N >= 0 andalso Start + N =< 16#7fffffffffffffff of
        true -> {ok,Start+N};
        false -> {error,einval}
    end;
seek(_, _, _) -> {error,einval}.

write(_, _) -> {error,erofs}.
pwrite(_, _, _) -> {error,erofs}.
write_file(_, _) -> {error,erofs}.
set_cwd(_) -> {error,enotsup}.
delete(_) -> {error,erofs}.
rename(_, _) -> {error,erofs}.
make_dir(_) -> {error,erofs}.
del_dir(_) -> {error,erofs}.
altname(_) -> {error,enotsup}.
write_file_info(_, _) -> {error,erofs}.
write_file_info(_, _, _) -> {error,erofs}.
read_link(_) -> {error,enotsup}.
read_link_all(_) -> {error,enotsup}.
make_link(_, _) -> {error,erofs}.
make_symlink(_, _) -> {error,erofs}.
copy(_, _, _) -> {error,enotsup}.
advise(_, _, _, _) -> {error,enotsup}.
allocate(_, _, _) -> {error,erofs}.
datasync(_) -> {error,enotsup}.
sync(_) -> {error,enotsup}.
truncate(_) -> {error,erofs}.
