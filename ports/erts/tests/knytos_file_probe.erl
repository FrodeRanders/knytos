%% SPDX-License-Identifier: Apache-2.0
-module(knytos_file_probe).
-include("file.hrl").
-export([run/0, boot_ready/1]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_file_failure,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit,true),
    Tid = logger_config:new(logger),
    true = logger_config:create(Tid,primary,
        #{level => none,metadata => #{},filters => [],filter_default => log,handlers => []}),
    Files = knytos_file_image:files(),
    DataName = "/capsule/data.bin",
    ConfigName = "/capsule/config/sys.config",
    BeamName = "/capsule/lib/knytos-1/ebin/knytos_code_payload.beam",
    Data = maps:get(DataName,Files),
    Config = maps:get(ConfigName,Files),
    Beam = maps:get(BeamName,Files),
    {error,enodev} = knytos_erts_file:read_file(DataName),
    Observer = self(),
    Script = {script,{"Knytos native file image","1"},
        [{preLoaded,[init,file,file_server,file_io_server]},
         {apply,{init,run_on_load_handlers,[]}},
         {apply,{?MODULE,boot_ready,[Observer]}},{progress,started}]},
    Init = spawn_link(fun() ->
        group_leader(self(),self()),
        init:boot_embedded([<<"-mode">>,<<"embedded">>],Script,Observer)
    end),
    receive {init_registered,Init} -> ok after 2000 -> error(file_init_timeout) end,
    Parent0 = self(),
    {Watch,WatchRef} = spawn_monitor(fun() ->
        receive stop -> ok
        after 2000 ->
            lists:foreach(fun(Pid) when is_pid(Pid) ->
                erlang:display({beam_file_wait,Pid,
                    process_info(Pid,[status,current_function,message_queue_len,messages])});
                (_) -> ok
            end,[Parent0,Init,whereis(erl_prim_loader),whereis(file_server_2)]),
            erlang:halt(abort)
        end
    end),
    Boot = receive {file_boot_ready,P} -> P after 2000 -> error(file_boot_timeout) end,
    BootRef = monitor(process,Boot),
    ok = init:notify_when_started(self()),
    Boot ! {release_file_boot,Observer},
    ok = init:wait_until_started(),
    down(BootRef,normal),
    {started,started} = init:get_status(),
    {error,enodev} = file_server:start_link(),
    undefined = whereis(file_server_2),
    {ok,Loader} = erl_prim_loader:start_embedded(Files),
    {ok,Server} = file_server:start_link(),
    Server = whereis(file_server_2),
    erlang:display({beam_file_phase,service_started}),
    {ok,Data} = file:read_file(DataName),
    {ok,Config} = file:read_file(list_to_binary(ConfigName)),
    {ok,Beam} = file:read_file(BeamName),
    <<"FOR1",_:32,"BEAM",_/binary>> = Beam,
    {ok,["config","data.bin","lib"]} = file:list_dir("/capsule"),
    {ok,#file_info{type=regular,size=1024,access=read}} = file:read_file_info(DataName),
    {ok,#file_info{type=directory}} = file:read_file_info("/capsule/config"),
    {ok,"/"} = file:get_cwd(),
    {error,enoent} = file:read_file("/capsule/missing"),
    {error,einval} = file:read_file("/capsule/../data.bin"),
    {error,eisdir} = file:read_file("/capsule/config"),
    {error,enotdir} = file:list_dir(DataName),
    {error,enotsup} = file:read_file_info(DataName,[{time,posix}]),
    {error,erofs} = file:write_file(DataName,<<"rejected">>),
    {error,erofs} = file:delete(DataName),
    {error,enotsup} = file:set_cwd("/capsule"),
    {ok,Data} = file:read_file(DataName),
    erlang:display({beam_file_phase,namespace_pass}),
    {ok,Fd} = file:open(DataName,[read,binary]),
    FdRef = monitor(process,Fd),
    {ok,<<0,1,2,3>>} = file:read(Fd,4),
    {ok,4} = file:position(Fd,cur),
    {error,einval} = file:position(Fd,{bof,-1}),
    {ok,4} = file:position(Fd,cur),
    {ok,1022} = file:position(Fd,{eof,-2}),
    {ok,<<254,255>>} = file:read(Fd,8),
    eof = file:read(Fd,1),
    ok = file:close(Fd), down(FdRef,normal),
    {ok,Text} = file:open(ConfigName,[]),
    TextRef = monitor(process,Text),
    "%% Knytos authenticated release configuration\n" = io:get_line(Text,[]),
    "[{knytos_demo,[{mode,headless}]}].\n" = io:get_line(Text,[]),
    eof = io:get_line(Text,[]),
    ok = file:close(Text), down(TextRef,normal),
    {ok,Raw} = file:open(DataName,[raw,binary]),
    #file_descriptor{data={Cursor,_,_,_}} = Raw,
    CursorRef = monitor(process,Cursor),
    {ok,<<10,11,12>>} = file:pread(Raw,10,3),
    {ok,0} = file:position(Raw,cur),
    {error,enotsup} = file:read_line(Raw),
    {error,enotsup} = file:pread(Raw,[{0,1}]),
    {error,erofs} = file:pwrite(Raw,[{0,<<1>>}]),
    {error,enotsup} = file:datasync(Raw),
    {ok,0} = file:position(Raw,cur),
    Parent = self(),
    {Borrower,BorrowRef} = spawn_monitor(fun() ->
        {error,not_owner} = file:read(Raw,1),
        {error,not_owner} = file:close(Raw),
        Parent ! {borrow_rejected,self()}
    end),
    receive {borrow_rejected,Borrower} -> ok after 2000 -> error(file_borrow_timeout) end,
    down(BorrowRef,normal),
    {ok,<<0,1>>} = file:read(Raw,2),
    {error,erofs} = file:write(Raw,<<1>>),
    {ok,2} = file:position(Raw,cur),
    ok = file:close(Raw), down(CursorRef,normal),
    {error,terminated} = file:read(Raw,1),
    erlang:display({beam_file_phase,handles_pass}),
    owner_drop(DataName,false),
    owner_drop(DataName,true),
    {error,erofs} = file:open(DataName,[write]),
    {error,enoent} = file:open("/capsule/missing",[read]),
    {error,enotsup} = file:open(DataName,[ram,read]),
    {ok,Data} = file:read_file(DataName),
    {ok,Snapshot} = file:open(DataName,[raw,binary]),
    #file_descriptor{data={SnapshotCursor,_,_,_}} = Snapshot,
    SnapshotRef = monitor(process,SnapshotCursor),
    ServerRef = monitor(process,Server),
    stopped = file_server:stop(), down(ServerRef,normal),
    undefined = whereis(file_server_2),
    LoaderRef = monitor(process,Loader),
    exit(Loader,shutdown), down(LoaderRef,shutdown),
    {error,enodev} = knytos_erts_file:read_file(DataName),
    {error,enodev} = file:open(DataName,[raw,binary]),
    {ok,<<0,1,2,3>>} = file:read(Snapshot,4),
    ok = file:close(Snapshot), down(SnapshotRef,normal),
    erlang:display({beam_file_phase,peer_loss_pass}),
    true = is_process_alive(Init),
    Watch ! stop, down(WatchRef,normal),
    erlang:display({beam_file_phase,service_stopped}),
    erlang:display({beam_file_content,byte_size(Data),lists:sum(binary_to_list(Data))}),
    erlang:display({knytos_beam_file,1024,handles_pass}),
    erlang:halt(abort).

owner_drop(Name,Raw) ->
    Parent = self(),
    {Owner,OwnerRef} = spawn_monitor(fun() ->
        Modes = case Raw of true -> [raw,read,binary]; false -> [read,binary] end,
        {ok,Handle} = file:open(Name,Modes),
        Child = case Handle of #file_descriptor{data={P,_,_,_}} -> P; P -> P end,
        {ok,<<0>>} = file:read(Handle,1),
        Parent ! {file_owner_ready,self(),Child},
        receive release -> ok end
    end),
    Child = receive {file_owner_ready,Owner,P} -> P after 2000 -> error(file_owner_timeout) end,
    Nested = case Raw of
        false ->
            %% Observe the actual managed owner edge before letting it die.
            {monitored_by,[Cursor]} = process_info(Child,monitored_by),
            [{Cursor,monitor(process,Cursor)}];
        true -> []
    end,
    ChildRef = monitor(process,Child),
    Owner ! release,
    down(OwnerRef,normal), down(ChildRef,normal),
    lists:foreach(fun({_Pid,Ref}) -> down(Ref,normal) end,Nested).

boot_ready(Observer) ->
    Observer ! {file_boot_ready,self()},
    receive {release_file_boot,Observer} -> ok after 2000 -> error(file_boot_release_timeout) end.

down(Ref,Reason) ->
    receive {'DOWN',Ref,process,_Pid,Reason} -> ok
    after 2000 -> error({file_down_timeout,Reason}) end.
